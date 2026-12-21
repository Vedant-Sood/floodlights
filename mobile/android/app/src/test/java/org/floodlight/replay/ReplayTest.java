package org.floodlight.replay;

import static org.junit.Assert.assertEquals;
import java.io.File;
import java.io.FileReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import org.junit.Test;

public class ReplayTest {
    @Test public void matchesDesktopGolden() throws Exception {
        File assets = new File(System.getProperty("fixtureDir"));
        try (FileReader input = new FileReader(new File(assets, "replay.csv"))) {
            assertEquals(Files.readString(new File(assets, "expected.csv").toPath(), StandardCharsets.UTF_8), Replay.run(input));
        }
    }
}
