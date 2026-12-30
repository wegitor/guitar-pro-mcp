"""Run the alphaTab score model in a local Node.js subprocess."""

import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import weakref


BACKEND = Path(__file__).resolve().parent
COMMAND_TIMEOUT = 30


def _stop(process):
    if process.poll() is None:
        process.kill()
        process.wait()
    process.stdin.close()
    process.stdout.close()


def _read_replies(stdout, replies):
    try:
        for line in stdout:
            replies.put(line)
    finally:
        replies.put(None)


class AlphaTabBridge:
    """Keep one editable score in the subprocess while the document is open."""

    def __init__(self):
        node = shutil.which("node")
        if node is None:
            raise RuntimeError("Guitar Pro .gp support requires Node.js 20 or newer")

        dependency_dir = Path(os.environ.get("GUITAR_PRO_MCP_GP_NODE_DIR", BACKEND)).resolve()
        if not (dependency_dir / "node_modules" / "@coderline" / "alphatab").is_dir():
            raise RuntimeError(
                "alphaTab is missing. Run npm ci --ignore-scripts in the Guitar Pro backend directory "
                "or set GUITAR_PRO_MCP_GP_NODE_DIR to a directory with the installed dependency"
            )
        self._process = subprocess.Popen(
            [node, str(BACKEND / "worker.mjs"), str(dependency_dir)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            encoding="utf-8",
            bufsize=1,
        )
        self._close = weakref.finalize(self, _stop, self._process)
        self._replies = queue.Queue()
        self._lock = threading.Lock()
        threading.Thread(
            target=_read_replies,
            args=(self._process.stdout, self._replies),
            daemon=True,
        ).start()

    def close(self):
        self._close()

    def call(self, operation, *args):
        with self._lock:
            try:
                self._process.stdin.write(json.dumps({"operation": operation, "args": args}) + "\n")
                self._process.stdin.flush()
                reply = self._replies.get(timeout=COMMAND_TIMEOUT)
                if reply is None:
                    raise RuntimeError("The .gp backend exited. Reload the score to continue.")
                result = json.loads(reply)
            except queue.Empty as error:
                self.close()
                raise RuntimeError("The .gp backend timed out. Reload the score to continue.") from error
            except (OSError, ValueError) as error:
                self.close()
                raise RuntimeError("The .gp backend stopped responding. Reload the score to continue.") from error
            if "error" in result:
                raise ValueError(result["error"])
            return result["result"]
