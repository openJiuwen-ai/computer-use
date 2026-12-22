// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.IO;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace ComputerUse.Windows
{
    // Optional ownership by the application that supervises the SDK client.
    // The supervisor starts one copy of this same executable before launching
    // its client. Both retain their normal job membership and user token.
    internal static class DirectedInputGuard
    {
        const string Variable = "COMPUTER_USE_WINDOWS_INPUT_GUARD";
        const string Prefix = "ComputerUse.Input.";
        static readonly ManualResetEventSlim bound = new ManualResetEventSlim();
        static volatile string endpoint;
        internal static bool Supervised { get { return endpoint != null; } }

        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool GetNamedPipeClientProcessId(SafePipeHandle pipe, out int pid);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool GetNamedPipeServerProcessId(SafePipeHandle pipe, out int pid);

        internal static void ReadEndpoint()
        {
            // Do not propagate the one-use address to applications, UIA
            // workers, capture processes, or a second driver.
            endpoint = Environment.GetEnvironmentVariable(Variable);
            if (Supervised) Environment.SetEnvironmentVariable(Variable, null);
        }

        static bool Parse(string address, out int pid, out Guid name)
        {
            pid = 0;
            name = Guid.Empty;
            if (String.IsNullOrEmpty(address)) return false;
            var parts = address.Split(':');
            return parts.Length == 2 && Int32.TryParse(parts[0], out pid) && pid > 0 &&
                   Guid.TryParseExact(parts[1], "N", out name);
        }

        // The driver has exactly one control reader. It can finish an
        // explicitly deferred launch but can never rebind a live owner.
        internal static void Bind(string address)
        {
            int pid;
            Guid name;
            if (endpoint != "pending" || !Parse(address, out pid, out name)) return;
            endpoint = address;
            bound.Set();
        }

        internal static DirectedInputPeer Connect(Request request, out StreamReader reader, out StreamWriter writer)
        {
            double start = Wire.Now;
            double until = start + Math.Min(1500, (request.Deadline - start) / 2);
            while (endpoint == "pending")
            {
                DirectedDeadline.BeforeWrite(request);
                double remaining = until - Wire.Now;
                if (remaining <= 0) throw new DirectedNotSent("input_unavailable", "input supervisor has not replied");
                bound.Wait((int)Math.Max(1, Math.Min(20, remaining)));
            }
            int pid;
            Guid name;
            if (!Parse(endpoint, out pid, out name))
                throw new IOException("invalid supervised input endpoint");
            var server = new DirectedInputPeer(pid);
            NamedPipeClientStream pipe = null;
            try
            {
                pipe = new NamedPipeClientStream(".", Prefix + name.ToString("N"), PipeDirection.InOut,
                        PipeOptions.Asynchronous, TokenImpersonationLevel.Identification);
                DirectedDeadline.BeforeWrite(request);
                pipe.Connect((int)Math.Max(1, until - Wire.Now));
                int actual;
                if (!GetNamedPipeServerProcessId(pipe.SafePipeHandle, out actual) || actual != pid || server.HasExited)
                    throw new IOException("input supervisor changed before connection");
                reader = new StreamReader(pipe, new UTF8Encoding(false));
                writer = new StreamWriter(pipe, new UTF8Encoding(false)) { AutoFlush = true };
                return server;
            }
            catch
            {
                if (pipe != null) pipe.Dispose();
                server.Dispose();
                throw;
            }
        }

        internal static int Run()
        {
            var access = new PipeSecurity();
            access.SetAccessRuleProtection(true, false);
            access.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.NetworkSid, null),
                PipeAccessRights.FullControl, AccessControlType.Deny));
            using (var self = WindowsIdentity.GetCurrent())
                access.AddAccessRule(new PipeAccessRule(self.User, PipeAccessRights.FullControl, AccessControlType.Allow));

            var name = Guid.NewGuid().ToString("N");
            using (var pipe = new NamedPipeServerStream(Prefix + name, PipeDirection.InOut, 1,
                       PipeTransmissionMode.Byte, PipeOptions.Asynchronous, 4096, 4096, access))
            {
                var stopped = new ManualResetEvent(false);
                new Thread(() => {
                    try { Console.ReadLine(); }
                    catch (IOException) { }
                    finally { stopped.Set(); }
                }) { IsBackground = true, Name = "Supervising application lifetime" }.Start();
                var opening = pipe.BeginWaitForConnection(null, null);
                Console.WriteLine(name);
                Console.Out.Flush();
                if (WaitHandle.WaitAny(new[] { stopped, opening.AsyncWaitHandle }) == 0) return 0;
                pipe.EndWaitForConnection(opening);
                int client;
                if (!GetNamedPipeClientProcessId(pipe.SafePipeHandle, out client)) return 1;
                var utf8 = new UTF8Encoding(false);
                var input = new StreamReader(pipe, utf8);
                var output = new StreamWriter(pipe, utf8) { AutoFlush = true };
                // The same input owner and the same cancellation protocol are
                // used as on anonymous stdio. Only the lifetime is different.
                return new DirectedInputHost(input, output, () => !stopped.WaitOne(0)).Run(client);
            }
        }
    }
}
