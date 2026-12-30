; Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
[Setup]
AppId=com.openjiuwen.cua.desktop
AppName=openJiuwen CUA
AppVersion={#ReleaseVersion}
VersionInfoVersion={#FileVersion}
VersionInfoProductTextVersion={#ReleaseVersion}
VersionInfoTextVersion={#ReleaseVersion}
AppPublisher=openJiuwen
DefaultDirName={localappdata}\Programs\openJiuwen CUA
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.18362
SetupIconFile={#Stage}\desktop.ico
UninstallDisplayIcon={app}\openJiuwen CUA.exe
DisableProgramGroupPage=yes
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "{#Stage}\app\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\openJiuwen CUA"; Filename: "{app}\openJiuwen CUA.exe"
Name: "{userdesktop}\openJiuwen CUA"; Filename: "{app}\openJiuwen CUA.exe"

[Run]
Filename: "{app}\openJiuwen CUA.exe"; Description: "{cm:LaunchProgram,openJiuwen CUA}"; Flags: postinstall nowait skipifsilent
