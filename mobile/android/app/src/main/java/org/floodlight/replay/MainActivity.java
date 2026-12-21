package org.floodlight.replay;

import android.app.Activity;
import android.os.Bundle;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

/** Offline fixture demonstration; no camera, microphone, models, or live alerts. */
public final class MainActivity extends Activity {
    private TextView status;
    private TextView details;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        ScrollView scroll = new ScrollView(this);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        int padding = (int) (20 * getResources().getDisplayMetrics().density);
        layout.setPadding(padding, padding, padding, padding);
        scroll.addView(layout);
        TextView title = new TextView(this);
        title.setText("Floodlight offline replay");
        title.setTextSize(24);
        if (android.os.Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        layout.addView(title);
        TextView scope = new TextView(this);
        scope.setText("Synthetic test only. No camera, microphone, live sensing or alerts. Continue using your cane or guide dog. This is not a crossing aid.");
        scope.setTextSize(18);
        layout.addView(scope);
        Button run = new Button(this);
        run.setText("Run offline replay");
        layout.addView(run);
        status = new TextView(this);
        status.setTextSize(20);
        status.setAccessibilityLiveRegion(ViewGroup.ACCESSIBILITY_LIVE_REGION_POLITE);
        status.setText("Ready to run synthetic replay.");
        layout.addView(status);
        details = new TextView(this);
        details.setTextSize(16);
        layout.addView(details);
        run.setOnClickListener(view -> runReplay());
        setContentView(scroll);
    }

    private String asset(String name) throws IOException {
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                getAssets().open(name), StandardCharsets.UTF_8))) {
            StringBuilder text = new StringBuilder();
            String line;
            while ((line = reader.readLine()) != null) text.append(line).append('\n');
            return text.toString();
        }
    }

    private void runReplay() {
        try (InputStreamReader input = new InputStreamReader(getAssets().open("replay.csv"), StandardCharsets.UTF_8)) {
            String output = Replay.run(input);
            boolean matches = output.equals(asset("expected.csv"));
            status.setText(matches ? "Replay passed: matches desktop fixture." : "Replay failed: output differs from desktop fixture.");
            details.setText("Source, capture milliseconds, processing milliseconds, decision:\n" + output);
        } catch (IOException | RuntimeException error) {
            status.setText("Replay failed: fixture could not be processed.");
            details.setText(error.getClass().getSimpleName());
        }
    }
}
