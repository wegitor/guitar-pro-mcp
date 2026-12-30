// Operations on alphaTab's Score model. MCP string numbers start at the
// highest string. alphaTab numbers strings from the lowest string.
export function scoreOperations(alphaTab) {
    const m = alphaTab.model;

    const scoreFields = {
        subtitle: "subTitle", words: "words", music: "music", tab: "tab",
        instructions: "instructions", notice: "notices",
    };
    const noteNames = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
    const durations = [1, 2, 4, 8, 16, 32, 64, 128, 256];

    function item(items, index, label) {
        if (!Number.isInteger(index) || index < 0 || index >= items.length) {
            throw new Error(`Invalid ${label} index ${index}`);
        }
        return items[index];
    }

    function range(value, min, max, label) {
        if (!Number.isInteger(value) || value < min || value > max) {
            throw new Error(`${label} must be an integer between ${min} and ${max}`);
        }
    }

    function addVoice(bar, index) {
        while (bar.voices.length <= index) {
            bar.addVoice(new m.Voice());
        }
        return bar.voices[index];
    }

    function appendBar(staff) {
        const bar = new m.Bar();
        staff.addBar(bar);
        addVoice(bar, 0).addBeat(new m.Beat());
        bar.voices[0].beats[0].isEmpty = true;
        return bar;
    }

    function addMeasure(score) {
        const bar = new m.MasterBar();
        const previous = score.masterBars.at(-1);
        if (previous) {
            bar.timeSignatureNumerator = previous.timeSignatureNumerator;
            bar.timeSignatureDenominator = previous.timeSignatureDenominator;
        }
        score.addMasterBar(bar);
        for (const track of score.tracks) {
            for (const staff of track.staves) {
                const previousBar = staff.bars.at(-1);
                const staffBar = appendBar(staff);
                if (previousBar) {
                    staffBar.keySignature = previousBar.keySignature;
                    staffBar.keySignatureType = previousBar.keySignatureType;
                    staffBar.clef = previousBar.clef;
                }
            }
        }
        return bar.index;
    }

    function addTrack(score, name) {
        const used = new Set(score.tracks.flatMap(track => [
            track.playbackInfo.primaryChannel, track.playbackInfo.secondaryChannel,
        ]));
        const channel = Array.from({ length: 16 }, (_, i) => i)
            .find(i => i !== 9 && !used.has(i));
        if (channel === undefined) {
            throw new Error("No free MIDI channel for a new .gp track");
        }
        const track = new m.Track();
        track.name = name;
        track.shortName = name.slice(0, 10);
        track.playbackInfo.program = 24;
        track.playbackInfo.primaryChannel = channel;
        track.playbackInfo.secondaryChannel = channel;
        score.addTrack(track);
        track.ensureStaveCount(1);
        const staff = track.staves[0];
        staff.stringTuning = m.Tuning.getDefaultTuningFor(6);
        staff.showTablature = true;
        for (const _bar of score.masterBars) {
            appendBar(staff);
        }
        return track.index;
    }

    function setTempo(score, index, tempo) {
        range(tempo, 1, 999, "Tempo");
        const bar = item(score.masterBars, index, "measure");
        bar.tempoAutomations = bar.tempoAutomations.filter(automation => automation.ratioPosition !== 0);
        bar.tempoAutomations.unshift(m.Automation.buildTempoAutomation(false, 0, tempo, 2, true));
        return true;
    }

    function create(title, artist) {
        const score = new m.Score();
        score.title = title;
        score.artist = artist;
        addMeasure(score);
        addTrack(score, "Guitar");
        setTempo(score, 0, 120);
        return score;
    }

    function notesOf(track) {
        return track.staves.flatMap(staff => staff.bars.flatMap(bar => bar.voices.flatMap(voice =>
            voice.beats.flatMap(beat => beat.notes.map(note => ({
                measure: bar.index,
                staff: staff.index,
                voice: voice.index,
                beat: beat.index,
                string: note.string > 0 ? staff.tuning.length - note.string + 1 : null,
                value: note.string > 0 ? note.fret : note.realValue,
                duration: beat.duration,
                is_dotted: beat.dots > 0,
                is_rest: beat.isRest,
                has_tie: note.isTieDestination,
            })))
        )));
    }

    function trackTab(track) {
        const lines = [`Track: ${track.name}`];
        for (const staff of track.staves) {
            if (staff.tuning.length === 0) {
                continue;
            }
            for (let string = 0; string < staff.tuning.length; string++) {
                const label = noteNames[staff.tuning[string] % 12];
                const bars = staff.bars.map(bar => {
                    const voices = bar.voices.filter(voice => !voice.isEmpty);
                    return voices.map(voice => voice.beats.map(beat => {
                        const note = beat.notes.find(note => note.string === staff.tuning.length - string);
                        return note ? `-${note.fret}-` : "---";
                    }).join("")).join("/");
                });
                lines.push(`${label}|${bars.join("|")}|`);
            }
        }
        return lines.join("\n");
    }

    function beatAt(score, trackIndex, measureIndex, beatIndex, voiceIndex = 0, staffIndex = 0) {
        const staff = item(item(score.tracks, trackIndex, "track").staves, staffIndex, "staff");
        const bar = item(staff.bars, measureIndex, "measure");
        return item(item(bar.voices, voiceIndex, "voice").beats, beatIndex, "beat");
    }

    function addNote(score, trackIndex, measureIndex, string, fret, duration, voiceIndex, beatIndex, staffIndex = 0) {
        const staff = item(item(score.tracks, trackIndex, "track").staves, staffIndex, "staff");
        const bar = item(staff.bars, measureIndex, "measure");
        range(voiceIndex, 0, 3, "Voice index");
        range(string, 1, staff.tuning.length, "String");
        range(fret, 0, 36, "Fret");
        const beatCount = bar.voices[voiceIndex]?.beats.length ?? 0;
        range(beatIndex, 0, beatCount, "Beat index");
        if (!durations.includes(duration)) {
            throw new Error("Invalid note duration");
        }
        const voice = addVoice(bar, voiceIndex);
        const beat = voice.beats[beatIndex] ?? new m.Beat();
        if (!voice.beats[beatIndex]) {
            voice.addBeat(beat);
        }
        if (beat.isEmpty || beat.notes.length === 0) {
            beat.duration = duration;
        }
        beat.isEmpty = false;
        const nativeString = staff.tuning.length - string + 1;
        const existing = beat.notes.find(note => note.string === nativeString);
        if (existing) {
            existing.fret = fret;
        } else {
            const note = new m.Note();
            note.string = nativeString;
            note.fret = fret;
            beat.addNote(note);
        }
        return true;
    }

    function transpose(score, index, semitones) {
        range(semitones, -127, 127, "Semitones");
        const track = item(score.tracks, index, "track");
        if (track.isPercussion) {
            throw new Error("A percussion track cannot be transposed");
        }
        const updates = [];
        for (const staff of track.staves) {
            for (const bar of staff.bars) {
                for (const voice of bar.voices) {
                    for (const beat of voice.beats) {
                        for (const note of beat.notes) {
                            if (note.string > 0) {
                                const fret = note.fret + semitones;
                                range(fret, 0, 36, "Transposed fret");
                                updates.push(() => { note.fret = fret; });
                            } else {
                                const pitch = note.octave * 12 + note.tone + semitones;
                                range(pitch, 0, 127, "Transposed MIDI pitch");
                                updates.push(() => {
                                    note.octave = Math.floor(pitch / 12);
                                    note.tone = pitch % 12;
                                });
                            }
                        }
                    }
                }
            }
        }
        updates.forEach(update => update());
        return true;
    }

    function getSections(score, sectionEnds) {
        const starts = score.masterBars.filter(bar => bar.section);
        return starts.map((bar, i) => ({
            name: bar.section.marker,
            text: bar.section.text,
            start_measure: bar.index,
            end_measure: sectionEnds.get(bar.index) ?? ((starts[i + 1]?.index ?? score.masterBars.length) - 1),
        }));
    }

    function getRepeats(score) {
        let start = 0;
        let alternatives = 0;
        const groups = [];
        for (const bar of score.masterBars) {
            if (bar.isRepeatStart) {
                start = bar.index;
                alternatives = 0;
            }
            alternatives |= bar.alternateEndings;
            if (bar.isRepeatEnd) {
                groups.push({
                    type: alternatives ? "alternate" : "normal",
                    repeat_count: bar.repeatCount,
                    endings: Array.from({ length: 8 }, (_, i) => i + 1)
                        .filter(ending => alternatives & (1 << (ending - 1))),
                    measures: Array.from({ length: bar.index - start + 1 }, (_, i) => start + i),
                    is_closed: true,
                });
                start = bar.index + 1;
                alternatives = 0;
            }
        }
        return groups;
    }

    function getStatistics(score) {
        const trackDetails = score.tracks.map(track => ({
            name: track.name,
            index: track.index,
            string_count: track.staves[0].tuning.length,
            measure_count: score.masterBars.length,
            note_count: notesOf(track).length,
            beat_count: track.staves.flatMap(staff => staff.bars.flatMap(bar =>
                bar.voices.flatMap(voice => voice.beats.filter(beat => !beat.isEmpty))
            )).length,
        }));
        return {
            title: score.title, track_count: score.tracks.length, measure_count: score.masterBars.length,
            total_notes: trackDetails.reduce((total, track) => total + track.note_count, 0),
            total_beats: trackDetails.reduce((total, track) => total + track.beat_count, 0),
            tracks: trackDetails,
        };
    }

    function readChord(score, track, measure, beat, voice, staff) {
        const chord = beatAt(score, track, measure, beat, voice, staff).chord;
        if (!chord) {
            return {};
        }
        return {
            name: chord.name, firstFret: chord.firstFret, strings: chord.strings,
            barres: chord.barreFrets.map(fret => ({ fret })),
        };
    }

    function addChord(score, track, measure, beat, data, voice, staff) {
        const target = beatAt(score, track, measure, beat, voice, staff);
        const chord = new m.Chord();
        const stencil = target.voice.bar.staff;
        const unsupported = Object.keys(data).filter(key => !["name", "strings", "firstFret", "barres"].includes(key));
        if (unsupported.length) {
            throw new Error(`Unsupported .gp chord properties: ${unsupported.join(", ")}`);
        }
        const frets = data.strings ?? stencil.tuning.map(() => -1);
        if (!Array.isArray(frets) || frets.length !== stencil.tuning.length) {
            throw new Error("Chord strings must match the staff tuning");
        }
        frets.forEach(fret => range(fret, -1, 36, "Chord fret"));
        chord.name = data.name ?? "";
        chord.firstFret = data.firstFret ?? 1;
        range(chord.firstFret, 0, 36, "First fret");
        chord.strings = frets;
        chord.showName = true;
        chord.showDiagram = true;
        chord.barreFrets = (data.barres ?? []).map(barre => {
            range(barre.fret, 0, 36, "Barre fret");
            return barre.fret;
        });
        stencil.addChord(chord.uniqueId, chord);
        target.chordId = chord.uniqueId;
        return true;
    }

    function getStructure(score, sectionEnds) {
        const markers = score.masterBars.flatMap(bar => {
            const result = [];
            if (bar.section) {
                result.push({ type: "marker", text: bar.section.marker, measure: bar.index });
            }
            if (bar.isDoubleBar) {
                result.push({ type: "double_bar", measure: bar.index });
            }
            for (const direction of bar.directions ?? []) {
                result.push({
                    type: "direction",
                    text: direction === m.Direction.TargetCoda ? "Coda" : m.Direction[direction],
                    measure: bar.index,
                });
            }
            return result;
        });
        return { sections: getSections(score, sectionEnds), repeat_groups: getRepeats(score), markers };
    }

    const edits = {
        add_track: addTrack,
        add_measure_header: addMeasure,
        add_note: addNote,
        add_chord: addChord,
        transpose_track: transpose,
        set_tempo: setTempo,
        set_time_signature(score, measure, numerator, denominator) {
            range(numerator, 1, 127, "Time signature numerator");
            if (!durations.includes(denominator)) {
                throw new Error("Invalid time signature denominator");
            }
            const bar = item(score.masterBars, measure, "measure");
            bar.timeSignatureNumerator = numerator;
            bar.timeSignatureDenominator = denominator;
            return true;
        },
        set_key_signature(score, measure, key) {
            range(key, -7, 7, "Key signature");
            item(score.masterBars, measure, "measure");
            for (const track of score.tracks) {
                for (const staff of track.staves) {
                    staff.bars[measure].keySignature = key;
                    staff.bars[measure].keySignatureType = m.KeySignatureType.Major;
                }
            }
            return true;
        },
        set_song_properties(score, title, artist, album, tempo) {
            if (tempo !== null) {
                setTempo(score, 0, tempo);
            }
            for (const [field, value] of Object.entries({ title, artist, album })) {
                if (value !== null) {
                    score[field] = value;
                }
            }
            return true;
        },
        set_track_properties(score, index, name, instrument, volume, pan) {
            const track = item(score.tracks, index, "track");
            for (const [value, min, max, label] of [
                [instrument, 0, 127, "Instrument"], [volume, 0, 100, "Volume"], [pan, -64, 63, "Pan"],
            ]) {
                if (value !== null) range(value, min, max, label);
            }
            if (name !== null) {
                track.name = name;
                track.shortName = name.slice(0, 10);
            }
            if (instrument !== null) track.playbackInfo.program = instrument;
            if (volume !== null) track.playbackInfo.volume = Math.round(volume * 16 / 100);
            if (pan !== null) track.playbackInfo.balance = Math.round((pan + 64) * 16 / 127);
            return true;
        },
        set_lyrics(score, text) {
            const staff = score.tracks[0].staves[0];
            const lyrics = new m.Lyrics();
            lyrics.text = text;
            staff.lyrics = [lyrics];
            return true;
        },
        set_advanced_metadata(score, data) {
            const entries = Object.entries(data);
            for (const [key, value] of entries) {
                if (!Object.hasOwn(scoreFields, key) ||
                    (key === "notice"
                        ? !Array.isArray(value) || value.some(line => typeof line !== "string")
                        : typeof value !== "string")) {
                    throw new Error(`Invalid .gp metadata field: ${key}`);
                }
            }
            for (const [key, value] of entries) {
                score[scoreFields[key]] = key === "notice" ? value.join("\n") : value;
            }
            return true;
        },
        add_repeat_group(score, start, end, type, count, endings) {
            const first = item(score.masterBars, start, "start measure");
            const last = item(score.masterBars, end, "end measure");
            range(end, start, score.masterBars.length - 1, "End measure");
            range(count, 1, 126, "Repeat count");
            const defaults = { normal: [], alternate: [], repeat_1st: [1], repeat_2nd: [2] };
            if (!Object.hasOwn(defaults, type)) {
                throw new Error("Invalid repeat type");
            }
            const values = endings ?? defaults[type];
            values.forEach(value => range(value, 1, 8, "Repeat ending"));
            first.isRepeatStart = true;
            last.repeatCount = count;
            last.alternateEndings = values.reduce((bits, value) => bits | (1 << (value - 1)), 0);
            score.rebuildRepeatGroups();
            return true;
        },
        add_section(score, start, end, name, text, color, sectionEnds) {
            const bar = item(score.masterBars, start, "start measure");
            range(end, start, score.masterBars.length - 1, "End measure");
            if (color !== null) {
                throw new Error("Section colors are unavailable for .gp files");
            }
            bar.section = Object.assign(new m.Section(), { marker: name, text: text ?? "" });
            sectionEnds.set(start, end);
            return true;
        },
        add_coda(score, measure) {
            const bar = item(score.masterBars, measure, "measure");
            for (const other of score.masterBars) other.directions?.delete(m.Direction.TargetCoda);
            bar.addDirection(m.Direction.TargetCoda);
            return true;
        },
        add_double_bar(score, measure) {
            item(score.masterBars, measure, "measure").isDoubleBar = true;
            for (const track of score.tracks) {
                for (const staff of track.staves) {
                    staff.bars[measure].barLineRight = m.BarLineStyle.LightLight;
                }
            }
            return true;
        },
        set_page_setup() {
            throw new Error("GP5 page setup fields are unavailable for .gp files");
        },
    };

    const reads = {
        get_song_info: score => ({
            title: score.title, artist: score.artist, album: score.album, copyright: score.copyright,
            subtitle: score.subTitle, notice: score.notices ? score.notices.split("\n") : [],
            track_count: score.tracks.length,
        }),
        get_tracks: score => score.tracks.map(track => ({
            name: track.name, index: track.index, strings: track.staves[0].tuning.length,
            instrument: track.playbackInfo.program, is_percussion: track.isPercussion,
            staves: track.staves.length,
        })),
        get_track_notes: (score, index) => notesOf(item(score.tracks, index, "track")),
        get_track_tab: (score, index) => trackTab(item(score.tracks, index, "track")),
        get_song_statistics: getStatistics,
        get_chord: readChord,
        get_repeat_groups: getRepeats,
        get_sections: getSections,
        get_song_structure: getStructure,
        get_lyrics: score => (score.tracks[0].staves[0].lyrics ?? []).map(lyrics => lyrics.text).filter(Boolean).join("\n"),
        get_advanced_metadata: score => Object.fromEntries(Object.entries(scoreFields).map(([key, field]) =>
            [key, key === "notice" ? (score[field] ? score[field].split("\n") : []) : score[field]]
        )),
        get_page_setup() {
            throw new Error("GP5 page setup fields are unavailable for .gp files");
        },
    };

    return { create, reads, edits };
}
