package org.floodlight.replay;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.Reader;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Narrow port of merge_replays and Freshness, not a sensor or hazard detector. */
public final class Replay {
    private Replay() {}
    private static final long MAX_AGE_MS = 200;

    private static final class Sample {
        final String source;
        final long capture, now;
        Sample(String source, long capture, long now) {
            this.source = source; this.capture = capture; this.now = now;
        }
    }

    /** Equivalent to desktop heapq.merge: ties preserve source order. */
    public static String run(Reader input) throws IOException {
        Map<String, List<Sample>> streams = new LinkedHashMap<>();
        BufferedReader lines = new BufferedReader(input);
        String line;
        while ((line = lines.readLine()) != null) {
            line = line.trim();
            if (line.isEmpty() || line.startsWith("#")) continue;
            String[] fields = line.split(",", -1);
            if (fields.length != 3 || fields[0].isEmpty()) throw new IOException("Invalid replay row");
            try {
                Sample sample = new Sample(fields[0], Long.parseLong(fields[1]), Long.parseLong(fields[2]));
                List<Sample> stream = streams.get(sample.source);
                if (stream == null) {
                    stream = new ArrayList<>();
                    streams.put(sample.source, stream);
                }
                if (!stream.isEmpty() && sample.capture < stream.get(stream.size() - 1).capture)
                    throw new IOException("Replay source is not sorted");
                stream.add(sample);
            } catch (NumberFormatException badNumber) {
                throw new IOException("Invalid timestamp", badNumber);
            }
        }
        if (streams.isEmpty()) throw new IOException("Replay is empty");
        List<List<Sample>> sources = new ArrayList<>(streams.values());
        int[] positions = new int[sources.size()];
        Map<String, Long> lastCapture = new HashMap<>();
        StringBuilder result = new StringBuilder();
        while (true) {
            int selected = -1;
            for (int i = 0; i < sources.size(); i++) {
                if (positions[i] == sources.get(i).size()) continue;
                if (selected == -1 || sources.get(i).get(positions[i]).capture <
                        sources.get(selected).get(positions[selected]).capture) selected = i;
            }
            if (selected == -1) break;
            Sample sample = sources.get(selected).get(positions[selected]++);
            Long previous = lastCapture.get(sample.source);
            long age = sample.now - sample.capture;
            boolean accepted = age >= 0 && age <= MAX_AGE_MS &&
                    (previous == null || sample.capture > previous);
            if (accepted) lastCapture.put(sample.source, sample.capture);
            result.append(sample.source).append(',').append(sample.capture).append(',')
                    .append(sample.now).append(',').append(accepted ? "accept" : "reject").append('\n');
        }
        return result.toString();
    }
}
