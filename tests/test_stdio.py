import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

import guitarpro
import mido


ROOT = Path(__file__).resolve().parents[1]


class StdioTest(unittest.TestCase):
    def test_tool_workflow(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryFile() as stderr:
            directory = Path(directory)
            with subprocess.Popen(
                [sys.executable, "-B", "-u", "-m", "src.run_mcp_server"],
                cwd=ROOT,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=stderr,
                text=True,
                encoding="utf-8",
            ) as process:
                timer = threading.Timer(20, process.kill)
                timer.start()
                try:
                    self.exercise_tools(process, directory)
                finally:
                    timer.cancel()
                    process.stdin.close()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                    stderr.seek(0)
                    if process.returncode:
                        print(stderr.read().decode("utf-8", errors="replace"), file=sys.stderr)
                self.assertEqual(process.returncode, 0)
                self.assertEqual(process.stdout.read(), "")

    def exercise_tools(self, process, directory):
        request_id = 0
        called = set()

        def request(method, params=None):
            nonlocal request_id
            message = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                message["params"] = params
            if method != "notifications/initialized":
                request_id += 1
                message["id"] = request_id
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()
            if "id" not in message:
                return None

            line = process.stdout.readline()
            self.assertTrue(line, f"Server did not reply to {message}")
            reply = json.loads(line)
            self.assertEqual(reply["id"], request_id, reply)
            self.assertIn("result", reply, reply)
            return reply["result"]

        def call(name, /, expected="success", **arguments):
            called.add(name)
            result = request("tools/call", {"name": name, "arguments": arguments})
            self.assertFalse(result.get("isError"), (name, result))
            payload = result["structuredContent"]
            self.assertEqual(payload["status"], expected, (name, payload))
            return payload

        initialized = request("initialize", {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "integration-test", "version": "1"},
        })
        self.assertIn("tools", initialized["capabilities"])
        request("notifications/initialized")
        tools = request("tools/list", {})["tools"]
        self.assertEqual(len(tools), 35)
        self.assertTrue(all("ctx" not in tool["inputSchema"]["properties"] for tool in tools))

        call("get_song_info", expected="error")
        call("create_new_gp_song", title="Stdio test")
        call("set_song_properties", title=None, album="Test album", tempo=None)
        info = call("get_song_info")["data"]
        self.assertEqual(info["title"], "Stdio test")
        self.assertEqual(info["album"], "Test album")
        track = call("add_gp_track", name="Test guitar")["track_index"]
        call("set_track_properties", expected="error", track_index=track, name="Invalid", instrument=128)
        call("set_track_properties", track_index=track, name=None, instrument=25)
        self.assertEqual(call("get_gp_tracks")["data"][track]["name"], "Test guitar")
        measure = call("add_gp_measure")["measure_index"]
        call("set_gp_time_signature", measure_index=measure, numerator=3, denominator=4)
        call("set_gp_key_signature", measure_index=measure, key=1)
        call("set_gp_tempo", measure_index=measure, tempo=100)
        call("add_gp_note", track_index=track, measure_index=measure, string=1, fret=2)
        call("transpose_track", track_index=track, semitones=1)
        notes = call("get_track_notes", track_index=track)["data"]
        self.assertEqual([note["value"] for note in notes], [3])
        self.assertIn("3", call("get_track_tab", track_index=track)["data"])
        self.assertEqual(call("get_song_statistics")["data"]["total_notes"], 1)

        position = {"track_index": track, "measure_index": measure, "beat_index": 0}
        call("add_chord", **position, chord_data={
            "name": "G", "root": "G", "strings": [3, 0, 0, 0, 2, 3],
            "fingerings": [{"finger": 3, "string": 1}],
        })
        chord = call("get_chord", **position)["data"]
        self.assertEqual(chord["name"], "G")
        self.assertEqual(chord["fingerings"], [{"finger": 3, "string": 1}])
        call("set_lyrics", lyrics="Test words")
        self.assertEqual(call("get_lyrics")["data"], "Test words")
        call("set_page_setup", page_setup={"pageSize": {"x": 220, "y": 300}, "headerAndFooter": 3})
        page_setup = call("get_page_setup")["data"]
        self.assertEqual(page_setup["pageSize"], {"x": 220, "y": 300})
        self.assertEqual(page_setup["headerAndFooter"], 3)
        call("set_advanced_metadata", metadata={"subtitle": "Test subtitle"})
        self.assertEqual(call("get_advanced_metadata")["data"]["subtitle"], "Test subtitle")

        call("add_repeat_group", start_measure=0, end_measure=measure, endings=None)
        self.assertEqual(call("get_repeat_groups")["data"][0]["measures"], [0, measure])
        call("add_section", start_measure=0, end_measure=measure, name="Intro", text=None, color=None)
        self.assertEqual(call("get_sections")["data"][0]["name"], "Intro")
        call("add_coda", measure_index=measure)
        call("add_double_bar", measure_index=measure)
        markers = call("get_song_structure")["data"]["markers"]
        self.assertEqual({marker["type"] for marker in markers}, {"marker", "direction", "double_bar"})

        gp5 = str(directory / "test.gp5")
        midi = str(directory / "test.mid")
        score_json = str(directory / "test.json")
        call("save_guitar_pro", file_path=gp5)
        saved = guitarpro.parse(gp5)
        self.assertEqual(saved.tracks[track].channel.instrument, 25)
        self.assertEqual(saved.measureHeaders[measure].keySignature.value, (1, 0))
        saved_beat = saved.tracks[0].measures[measure].voices[0].beats[0]
        self.assertEqual(saved_beat.effect.mixTableChange.tempo.value, 100)
        self.assertTrue(saved.measureHeaders[measure].hasDoubleBar)
        self.assertEqual(saved.measureHeaders[measure].direction.name, "Coda")
        call("load_guitar_pro", file_path=gp5)
        self.assertEqual(call("get_chord", **position)["data"]["name"], "G")
        self.assertEqual(call("get_lyrics")["data"], "Test words")
        call("export_to_midi", file_path=midi)
        exported = mido.MidiFile(midi)
        notes_on = [message for midi_track in exported.tracks
                    for message in midi_track if message.type == "note_on"]
        self.assertEqual([(message.note, message.time) for message in notes_on], [(67, 1920)])
        tempos = [mido.tempo2bpm(message.tempo) for message in exported.tracks[0]
                  if message.type == "set_tempo"]
        self.assertEqual(tempos, [120, 100])
        call("export_to_json", file_path=score_json)
        call("create_new_gp_song")
        call("import_from_json", file_path=score_json)
        self.assertEqual(call("get_song_info")["data"]["title"], "Stdio test")
        self.assertEqual(call("get_track_notes", track_index=track)["data"], notes)
        self.assertEqual(called, {tool["name"] for tool in tools})


if __name__ == "__main__":
    unittest.main()
