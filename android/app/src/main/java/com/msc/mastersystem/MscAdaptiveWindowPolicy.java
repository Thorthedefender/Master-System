package com.msc.mastersystem;

final class MscAdaptiveWindowPolicy {
    enum SizeClass { COMPACT, MEDIUM, EXPANDED }

    private MscAdaptiveWindowPolicy() {}

    static SizeClass classify(int widthDp) {
        if (widthDp >= 840) return SizeClass.EXPANDED;
        if (widthDp >= 600) return SizeClass.MEDIUM;
        return SizeClass.COMPACT;
    }

    static boolean useSidePane(int widthDp, boolean verticalSeparatingFold) {
        return verticalSeparatingFold || classify(widthDp) != SizeClass.COMPACT;
    }

    static int chromeWidthDp(int widthDp) {
        SizeClass size = classify(widthDp);
        if (size == SizeClass.EXPANDED) return 340;
        if (size == SizeClass.MEDIUM) return 280;
        return widthDp;
    }

    static String label(int widthDp, boolean separatingFold, boolean verticalFold) {
        String base = classify(widthDp).name().toLowerCase();
        if (!separatingFold) return base;
        return base + (verticalFold ? " · vertical fold" : " · tabletop fold");
    }
}
