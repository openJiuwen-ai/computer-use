"""Frozen fingerprints of the v8 public requests from the original runtime."""

from types import SimpleNamespace
from unittest import TestCase

from computer_use_agent.async_agent import DEFAULT_FAST_PROTOCOL, FORMAT_VERSION
from computer_use_agent.async_agent.common import digest, pack
from computer_use_agent.async_agent.fast_chat import MODES, FastChat
from computer_use_agent.async_agent.journal import Journal
from computer_use_agent.async_agent.model import compose
from computer_use_agent.async_agent.policy import BASELINE, chat_mode, fast_output
from computer_use_agent.async_agent.views import project
from computer_use_agent.async_agent.wire import Part

EXPECTED = {
    "baseline": "link-1",
    "window/main/fast/False": "ba50f1f9faf08df10fd1c646c5af98b8e9dab182b362f8943716c0f08fc6b226",
    "window/main/fast/True": "bb706e282e1abc8d6bfb1f6b37a66de6d3db10c03a9524403c25afd357039452",
    "window/main/main/False": "cab760230c6a492182bfc0186ffee36e73ec5785145583ccb9860b20cd6d757a",
    "window/state/fast/False": "ad4baf232f60af53930354188dd80c5ba063700b3bbf8bb39526ffa86efa1a6b",
    "window/fast/fast/True": "2f170f2e4c7d95cf27a92506c570327fc3e52099afb2f48f582f34fb95658231",
    "window/fast/fast/False": "fc31c2a11b387600849d597146f06d0875bf21383c2caa555180f9f110812cd1",
    "desktop/main/fast/False": "ba50f1f9faf08df10fd1c646c5af98b8e9dab182b362f8943716c0f08fc6b226",
    "desktop/main/fast/True": "bb706e282e1abc8d6bfb1f6b37a66de6d3db10c03a9524403c25afd357039452",
    "desktop/main/main/False": "0667b1411edd68c9cbd21bc3502458f4bf918159a3ce847d1f3352188ace89e0",
    "desktop/state/fast/False": "ad4baf232f60af53930354188dd80c5ba063700b3bbf8bb39526ffa86efa1a6b",
    "desktop/fast/fast/True": "053b2372d87e71bd694996a3d55271baf351ab41c8837b26ad59bd9a1d3a7759",
    "desktop/fast/fast/False": "365c4a002c5b084bec9f6649836350b438d30ac4d3dae11c3c89ae360a0507dc",
}


def signatures(rules=BASELINE, *, image="", protocol="lines", version=3):
    """Fingerprints of representative public requests, including native tool schemas."""
    log = Journal()
    stage = log.add("user", "user", text="Select West").seq
    frame = SimpleNamespace(
        seq=log.add("observer", "observation", tree="1 button West").seq,
        view=SimpleNamespace(text=pack({"tree": "1 button West"})),
        image=image,
        observed_ms=123.0,
    )
    log.add("fast", "fact", through=frame.seq, frame=frame.seq, call=0, text="fact West")
    sig = {"baseline": rules.name}
    mode = chat_mode(protocol)
    for scope in ("window", "desktop"):
        for role, owner, active in (
            ("main", "fast", False),
            ("main", "fast", True),
            ("main", "main", False),
            ("state", "fast", False),
            ("fast", "fast", True),
            ("fast", "fast", False),
        ):
            d = rules.apply(
                project(
                    log,
                    frame,
                    actor=role,
                    owner=owner,
                    scope=scope,
                    stage=stage,
                    assignment={"instruction": "Read", "product": ""} if active else None,
                    workers={},
                    version=version,
                    dialogue=mode in MODES,
                )
            )
            d = fast_output(d, protocol)
            if mode in MODES:
                d = FastChat(mode).apply(d, {}, stage, 0)
            part = Part("inputs", d.inputs(), ())
            wire = compose(
                {"main": "strategy", "state": "solve", "fast": "consider"}[role],
                [part],
                (),
                None,
                "",
            )
            sig[f"{scope}/{role}/{owner}/{active}"] = digest(wire)
    return sig


def hybrid_signatures(protocol="lines", version=3):
    # Static PNG so wire digests are independent of the local image encoder.
    return signatures(
        protocol=protocol,
        version=version,
        image=("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC"),
    )


class Contract(TestCase):
    def test_default_public_requests(self):
        self.assertEqual(hybrid_signatures(DEFAULT_FAST_PROTOCOL, FORMAT_VERSION), EXPECTED)
