// The MCP JSON interchange format is independent of alphaTab's internal serialization.
export function exportNotation(score) {
    const metadata = {
        title: score.title, artist: score.artist, album: score.album, copyright: score.copyright,
        subtitle: score.subTitle, music: score.music, author: score.words, transcriber: score.tab,
        instructions: score.instructions, comments: score.notices ? score.notices.split("\n") : [],
        tempo: score.tempo,
    };
    const measures = score.masterBars.map(bar => ({
        numerator: bar.timeSignatureNumerator, denominator: bar.timeSignatureDenominator,
        repeat_start: bar.isRepeatStart, repeat_count: bar.repeatCount, endings: bar.alternateEndings,
        double_bar: bar.isDoubleBar, directions: [...(bar.directions ?? [])],
        section: bar.section ? { marker: bar.section.marker, text: bar.section.text } : null,
        tempos: bar.tempoAutomations.map(tempo => ({ bpm: tempo.value, position: tempo.ratioPosition })),
    }));
    const tracks = score.tracks.map(track => {
        const staves = track.staves.map(staff => ({
            strings: staff.tuning.map((value, index) => ({ number: index + 1, value })),
            capo: staff.capo, is_percussion: staff.isPercussion,
            lyrics: (staff.lyrics ?? []).map(line => ({
                text: line.text, start_bar: line.startBar, voice: line.voice,
            })),
            measures: staff.bars.map(bar => ({
                index: bar.index, key: bar.keySignature, key_type: bar.keySignatureType, clef: bar.clef,
                voices: bar.voices.map(voice => ({
                    index: voice.index,
                    beats: voice.beats.map((beat, index) => ({
                        index, empty: beat.isEmpty, text: beat.text,
                        duration: {
                            value: beat.duration, is_dotted: beat.dots > 0, is_rest: beat.isRest, dots: beat.dots,
                            tuplet_numerator: beat.tupletNumerator, tuplet_denominator: beat.tupletDenominator,
                        },
                        chord: beat.chord ? {
                            name: beat.chord.name, first_fret: beat.chord.firstFret,
                            strings: beat.chord.strings, barre_frets: beat.chord.barreFrets,
                        } : null,
                        notes: beat.notes.map(note => ({
                            string: note.string > 0 ? staff.tuning.length - note.string + 1 : null,
                            value: note.string > 0 ? note.fret : note.realValue,
                            velocity: note.playbackVelocity > 0 ? note.playbackVelocity : 95,
                            is_tied: note.isTieDestination, is_rest: false,
                            octave: note.octave, tone: note.tone, percussion: note.percussionArticulation,
                        })),
                    })),
                })),
            })),
        }));
        return {
            name: track.name, index: track.index, is_percussion: track.isPercussion,
            channel: {
                channel: track.playbackInfo.primaryChannel, effectChannel: track.playbackInfo.secondaryChannel,
                instrument: track.playbackInfo.program, volume: track.playbackInfo.volume,
                balance: track.playbackInfo.balance,
            },
            strings: staves[0].strings, measures: staves[0].measures, staves,
        };
    });
    return { format: "gp", format_version: 1, metadata, measures, tracks };
}

export function importNotation(alphaTab, settings, data) {
    if (data.format_version !== 1 || !data.measures?.length || !data.tracks?.length) {
        throw new Error("Expected a nonempty Guitar Pro .gp notation JSON document (version 1)");
    }
    const m = alphaTab.model;
    const metadata = data.metadata ?? {};
    const score = Object.assign(new m.Score(), {
        title: metadata.title ?? "", artist: metadata.artist ?? "", album: metadata.album ?? "",
        copyright: metadata.copyright ?? "", subTitle: metadata.subtitle ?? "", music: metadata.music ?? "",
        words: metadata.author ?? "", tab: metadata.transcriber ?? "", instructions: metadata.instructions ?? "",
        notices: (metadata.comments ?? []).join("\n"),
    });
    for (const measure of data.measures) {
        const bar = Object.assign(new m.MasterBar(), {
            timeSignatureNumerator: measure.numerator, timeSignatureDenominator: measure.denominator,
            isRepeatStart: measure.repeat_start, repeatCount: measure.repeat_count, alternateEndings: measure.endings,
            isDoubleBar: measure.double_bar,
        });
        if (measure.section) {
            bar.section = Object.assign(new m.Section(), {
                marker: measure.section.marker, text: measure.section.text,
            });
        }
        if (measure.directions?.length) bar.directions = new Set(measure.directions);
        for (const tempo of measure.tempos ?? []) {
            bar.tempoAutomations.push(m.Automation.buildTempoAutomation(false, tempo.position, tempo.bpm, 2));
        }
        score.addMasterBar(bar);
    }
    for (const trackData of data.tracks) {
        const track = new m.Track();
        track.name = trackData.name ?? "Track";
        track.shortName = track.name.slice(0, 10);
        const channel = trackData.channel ?? {};
        Object.assign(track.playbackInfo, {
            primaryChannel: channel.channel ?? 0,
            secondaryChannel: channel.effectChannel ?? channel.channel ?? 0,
            program: channel.instrument ?? 24, volume: channel.volume ?? 15, balance: channel.balance ?? 8,
        });
        score.addTrack(track);
        if (!trackData.staves?.length) throw new Error("Each .gp JSON track must contain a staff");
        for (const staffData of trackData.staves) {
            const staff = new m.Staff();
            track.addStaff(staff);
            staff.stringTuning.tunings = staffData.strings.map(string => string.value);
            staff.showTablature = staff.tuning.length > 0;
            staff.capo = staffData.capo ?? 0;
            staff.isPercussion = staffData.is_percussion ?? false;
            staff.lyrics = (staffData.lyrics ?? []).map(line => Object.assign(new m.Lyrics(), {
                text: line.text, startBar: line.start_bar, voice: line.voice,
            }));
            if (staffData.measures?.length !== score.masterBars.length) {
                throw new Error("Each .gp JSON staff must have the declared number of measures");
            }
            for (const measure of staffData.measures) {
                const bar = Object.assign(new m.Bar(), {
                    keySignature: measure.key, keySignatureType: measure.key_type, clef: measure.clef,
                    barLineRight: score.masterBars[staff.bars.length].isDoubleBar
                        ? m.BarLineStyle.LightLight : m.BarLineStyle.Automatic,
                });
                staff.addBar(bar);
                if (!measure.voices?.length || measure.voices.length > 4) {
                    throw new Error("Each .gp JSON measure must have one to four voices");
                }
                for (const voiceData of measure.voices) {
                    const voice = new m.Voice();
                    bar.addVoice(voice);
                    for (const beatData of voiceData.beats) {
                        const duration = beatData.duration;
                        const beat = Object.assign(new m.Beat(), {
                            isEmpty: beatData.empty, text: beatData.text,
                            duration: duration.value, dots: duration.dots,
                            tupletNumerator: duration.tuplet_numerator, tupletDenominator: duration.tuplet_denominator,
                        });
                        voice.addBeat(beat);
                        if (beatData.chord) {
                            const data = beatData.chord;
                            const chord = Object.assign(new m.Chord(), {
                                name: data.name, firstFret: data.first_fret, strings: data.strings,
                                barreFrets: data.barre_frets, showName: true, showDiagram: true,
                            });
                            staff.addChord(chord.uniqueId, chord);
                            beat.chordId = chord.uniqueId;
                        }
                        for (const noteData of beatData.notes) {
                            const note = Object.assign(new m.Note(), {
                                string: noteData.string === null ? -1 : staff.tuning.length - noteData.string + 1,
                                fret: noteData.string === null ? -1 : noteData.value,
                                octave: noteData.octave, tone: noteData.tone,
                                percussionArticulation: noteData.percussion, isTieDestination: noteData.is_tied,
                            });
                            beat.addNote(note);
                        }
                    }
                }
            }
        }
    }
    score.finish(settings);
    return score;
}
