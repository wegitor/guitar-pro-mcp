import { Console } from "node:console";
import { createRequire } from "node:module";
import { mkdtemp, readFile, rename, rm, writeFile } from "node:fs/promises";
import { basename, dirname, join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { scoreOperations } from "./score.mjs";
import { exportNotation, importNotation } from "./notation.mjs";

globalThis.console = new Console({ stdout: process.stderr, stderr: process.stderr });
const alphaTab = createRequire(join(process.argv[2], "package.json"))("@coderline/alphatab");
const settings = new alphaTab.Settings();
const operations = scoreOperations(alphaTab);
const losses = [
    "The output is a GP7-compatible .gp file. GP8-specific playback, engraving and application settings may change.",
];

let score = null;
let original = null;
let dirty = false;
const sectionEnds = new Map();

async function atomicWrite(path, data) {
    const directory = await mkdtemp(join(dirname(path), ".guitar-pro-mcp-"));
    const staged = join(directory, basename(path));
    try {
        await writeFile(staged, data);
        await rename(staged, path);
    } finally {
        await rm(directory, { recursive: true, force: true });
    }
}

function sensitiveFeatures(currentScore) {
    const features = [];
    if (currentScore.backingTrack || currentScore.masterBars.some(bar => bar.syncPoints?.length)) {
        features.push("backing audio or audio sync points");
    }
    return features;
}

function samePath(left, right) {
    return process.platform === "win32" ? left.toLowerCase() === right.toLowerCase() : left === right;
}

async function save(path, allowLossy) {
    if (original && !dirty) {
        if (!samePath(original.path, path)) {
            await atomicWrite(path, original.bytes);
        }
        return [];
    }
    const features = sensitiveFeatures(score);
    if (!allowLossy && original && (samePath(original.path, path) || features.length > 0)) {
        const detail = features.length ? ` Detected ${features.join(", ")}.` : "";
        throw new Error(`Saving this edited .gp requires allow_lossy=true.${detail} Save to a different file to keep the source.`);
    }
    score.finish(settings);
    const bytes = new alphaTab.exporter.Gp7Exporter().export(score, settings);
    await atomicWrite(path, bytes);
    return [
        ...losses,
        ...features.map(feature => `Check preservation of ${feature} in Guitar Pro 8.`),
    ];
}

function renderMidi() {
    score.finish(settings);
    const midi = new alphaTab.midi.MidiFile();
    midi.format = alphaTab.midi.MidiFileFormat.MultiTrack;
    const handler = new alphaTab.midi.AlphaSynthMidiFileHandler(midi, true);
    new alphaTab.midi.MidiFileGenerator(score, settings, handler).generate();
    return midi.toBinary();
}

async function handle(operation, args) {
    if (operation === "load_file" || operation === "load_legacy") {
        const path = resolve(args[0]);
        const bytes = await readFile(path);
        const loaded = alphaTab.importer.ScoreLoader.loadScoreFromBytes(bytes, settings);
        if (!loaded.tracks.length || !loaded.masterBars.length) {
            throw new Error("The Guitar Pro file contains no tracks or measures");
        }
        score = loaded;
        original = operation === "load_file" ? { path, bytes } : null;
        dirty = false;
        sectionEnds.clear();
        return sensitiveFeatures(score);
    }
    if (operation === "create_new_song") {
        score = operations.create(...args);
        original = null;
        dirty = true;
        sectionEnds.clear();
        return true;
    }
    if (operation === "import_from_json") {
        score = importNotation(alphaTab, settings, args[0]);
        original = null;
        dirty = true;
        sectionEnds.clear();
        return true;
    }
    if (!score) {
        throw new Error("No song is currently loaded");
    }
    if (operation === "save_file") {
        return save(resolve(args[0]), args[1]);
    }
    if (operation === "export_to_midi") {
        await atomicWrite(resolve(args[0]), renderMidi());
        return true;
    }
    if (operation === "export_to_json") {
        await atomicWrite(resolve(args[0]), JSON.stringify(exportNotation(score), null, 2) + "\n");
        return true;
    }
    if (Object.hasOwn(operations.edits, operation)) {
        if (operation === "add_section") args.push(sectionEnds);
        const result = operations.edits[operation](score, ...args);
        dirty = true;
        return result;
    }
    if (Object.hasOwn(operations.reads, operation)) {
        if (operation === "get_sections" || operation === "get_song_structure") args.push(sectionEnds);
        return operations.reads[operation](score, ...args);
    }
    throw new Error(`Unsupported .gp operation: ${operation}`);
}

const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
for await (const line of input) {
    try {
        const request = JSON.parse(line);
        const result = await handle(request.operation, request.args);
        process.stdout.write(JSON.stringify({ result }) + "\n");
    } catch (error) {
        process.stdout.write(JSON.stringify({ error: error.message ?? String(error) }) + "\n");
    }
}
