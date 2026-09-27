package com.msc.mastersystem;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class MscAdaptiveWindowPolicyTest {
    @Test
    public void classifiesCompactMediumAndExpandedWidths() {
        assertEquals(
                MscAdaptiveWindowPolicy.SizeClass.COMPACT,
                MscAdaptiveWindowPolicy.classify(599));
        assertEquals(
                MscAdaptiveWindowPolicy.SizeClass.MEDIUM,
                MscAdaptiveWindowPolicy.classify(600));
        assertEquals(
                MscAdaptiveWindowPolicy.SizeClass.EXPANDED,
                MscAdaptiveWindowPolicy.classify(840));
    }

    @Test
    public void mediumAndExpandedWindowsUseSidePane() {
        assertFalse(MscAdaptiveWindowPolicy.useSidePane(480, false));
        assertTrue(MscAdaptiveWindowPolicy.useSidePane(600, false));
        assertTrue(MscAdaptiveWindowPolicy.useSidePane(1000, false));
    }

    @Test
    public void separatingVerticalFoldForcesDualPaneEvenAtCompactWidth() {
        assertTrue(MscAdaptiveWindowPolicy.useSidePane(480, true));
        assertEquals(
                "compact · vertical fold",
                MscAdaptiveWindowPolicy.label(480, true, true));
        assertEquals(
                "medium · tabletop fold",
                MscAdaptiveWindowPolicy.label(700, true, false));
    }

    @Test
    public void railWidthTracksWindowClass() {
        assertEquals(480, MscAdaptiveWindowPolicy.chromeWidthDp(480));
        assertEquals(280, MscAdaptiveWindowPolicy.chromeWidthDp(700));
        assertEquals(340, MscAdaptiveWindowPolicy.chromeWidthDp(1000));
    }
}
