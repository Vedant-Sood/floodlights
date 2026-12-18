import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import httpx
import numpy as np
import onnx
import pytest
from onnx import TensorProto, helper

from floodlight.models import runtime
from floodlight.models.download import pull, verified
from floodlight.models.registry import ModelSpec, registry


def test_registered_sizes_and_unique_models():
    models = registry()
    assert set(models) == {"detector", "depth", "audio"}
    assert sum(spec.size_bytes for spec in models.values()) < 300_000_000


def test_resume_and_reject_corrupt_artifact(tmp_path):
    data = b"small-test-model"
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.headers.get("Range"))
            offset = 5 if requests[-1] else 0
            self.send_response(206 if offset else 200)
            if offset:
                self.send_header("Content-Range", f"bytes 5-{len(data) - 1}/{len(data)}")
            self.end_headers()
            self.wfile.write(data[offset:])

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            spec = ModelSpec(
                id="test",
                url=f"http://127.0.0.1:{server.server_port}",
                sha256=hashlib.sha256(data).hexdigest(),
                size_bytes=len(data),
                license="test",
                input_shape=(1,),
                preprocessing="none",
                labels_file=None,
            )
            path = spec.path(tmp_path)
            path.with_suffix(".partial").write_bytes(data[:5])
            with httpx.Client(timeout=2, trust_env=False) as client:
                assert pull(spec, tmp_path, client) == path
                assert verified(path, spec)
                assert requests == ["bytes=5-"]
                wrong = spec.model_copy(update={"sha256": "0" * 64})
                with pytest.raises(ValueError, match="SHA-256"):
                    pull(wrong, tmp_path, client)
                assert not wrong.path(tmp_path).exists()
        finally:
            server.shutdown()
            thread.join()


def test_cpu_provider_fallback_executes_tiny_model(tmp_path: Path, monkeypatch):
    io_in = helper.make_tensor_value_info("x", TensorProto.FLOAT, [1])
    io_out = helper.make_tensor_value_info("y", TensorProto.FLOAT, [1])
    node = helper.make_node("Identity", ["x"], ["y"])
    model = helper.make_model(
        helper.make_graph([node], "identity", [io_in], [io_out]),
        opset_imports=[helper.make_opsetid("", 13)],
        ir_version=8,
    )
    path = tmp_path / "identity.onnx"
    onnx.save(model, path)
    original = runtime.ort.InferenceSession

    def session(*args, providers, **kwargs):
        if "CUDAExecutionProvider" in providers:
            raise RuntimeError("injected provider failure")
        return original(*args, providers=providers, **kwargs)

    monkeypatch.setattr(
        runtime.ort, "get_available_providers", lambda: ["CUDAExecutionProvider", runtime.CPU]
    )
    monkeypatch.setattr(runtime.ort, "InferenceSession", session)
    opened = runtime.open_session(path, ["CUDAExecutionProvider"], 1)
    assert opened.get_providers() == [runtime.CPU]
    assert opened.run(None, {"x": np.asarray([7], dtype=np.float32)})[0].tolist() == [7]
