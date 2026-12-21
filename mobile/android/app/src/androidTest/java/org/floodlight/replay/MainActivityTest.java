package org.floodlight.replay;

import android.test.ActivityInstrumentationTestCase2;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.TextView;

/** Exercises the launcher activity and its replay button on an Android device. */
@SuppressWarnings("deprecation")
public class MainActivityTest extends ActivityInstrumentationTestCase2<MainActivity> {
    public MainActivityTest() { super(MainActivity.class); }

    private TextView findText(View view, String text) {
        if (view instanceof TextView && text.contentEquals(((TextView) view).getText())) return (TextView) view;
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                TextView found = findText(group.getChildAt(i), text);
                if (found != null) return found;
            }
        }
        return null;
    }

    public void testReplayFromActivity() throws Throwable {
        MainActivity activity = getActivity();
        View root = activity.getWindow().getDecorView();
        TextView run = findText(root, "Run offline replay");
        assertTrue(run instanceof Button);
        runTestOnUiThread(run::performClick);
        getInstrumentation().waitForIdleSync();
        assertNotNull(findText(root, "Replay passed: matches desktop fixture."));
    }
}
