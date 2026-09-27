package com.msc.mastersystem;

import android.app.Activity;
import android.graphics.Rect;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.window.java.layout.WindowInfoTrackerCallbackAdapter;
import androidx.window.layout.DisplayFeature;
import androidx.window.layout.FoldingFeature;
import androidx.window.layout.WindowInfoTracker;
import androidx.window.layout.WindowLayoutInfo;

import java.util.List;
import java.util.function.Consumer;

final class MscFoldLayoutController implements Consumer<WindowLayoutInfo> {
    private final Activity activity;
    private final LinearLayout root;
    private final LinearLayout chrome;
    private final LinearLayout navigation;
    private final LinearLayout statusRow;
    private final View foldSpacer;
    private final View content;
    private final TextView postureStatus;
    private final WindowInfoTrackerCallbackAdapter tracker;
    private FoldingFeature fold;

    MscFoldLayoutController(
            Activity activity,
            LinearLayout root,
            LinearLayout chrome,
            LinearLayout navigation,
            LinearLayout statusRow,
            View foldSpacer,
            View content,
            TextView postureStatus) {
        this.activity = activity;
        this.root = root;
        this.chrome = chrome;
        this.navigation = navigation;
        this.statusRow = statusRow;
        this.foldSpacer = foldSpacer;
        this.content = content;
        this.postureStatus = postureStatus;
        this.tracker = new WindowInfoTrackerCallbackAdapter(
                WindowInfoTracker.getOrCreate(activity));
    }

    void start() {
        tracker.addWindowLayoutInfoListener(activity, Runnable::run, this);
        apply();
    }

    void stop() {
        tracker.removeWindowLayoutInfoListener(this);
    }

    @Override
    public void accept(WindowLayoutInfo info) {
        fold = firstSeparatingFold(info.getDisplayFeatures());
        apply();
    }

    private FoldingFeature firstSeparatingFold(List<DisplayFeature> features) {
        for (DisplayFeature feature : features) {
            if (feature instanceof FoldingFeature) {
                FoldingFeature candidate = (FoldingFeature) feature;
                if (candidate.isSeparating()) return candidate;
            }
        }
        return null;
    }

    private void apply() {
        int widthDp = Math.max(1, activity.getResources().getConfiguration().screenWidthDp);
        boolean separating = fold != null && fold.isSeparating();
        boolean verticalFold = separating
                && FoldingFeature.Orientation.VERTICAL.equals(fold.getOrientation());
        boolean horizontalFold = separating
                && FoldingFeature.Orientation.HORIZONTAL.equals(fold.getOrientation());
        boolean sidePane = MscAdaptiveWindowPolicy.useSidePane(widthDp, verticalFold);

        postureStatus.setText(MscAdaptiveWindowPolicy.label(
                widthDp, separating, verticalFold).toUpperCase());

        navigation.setOrientation(sidePane ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        statusRow.setOrientation(sidePane ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        statusRow.setGravity(sidePane ? Gravity.START : Gravity.CENTER_VERTICAL);
        for (int index = 0; index < navigation.getChildCount(); index++) {
            View child = navigation.getChildAt(index);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    sidePane ? ViewGroup.LayoutParams.MATCH_PARENT : ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT);
            if (sidePane) lp.topMargin = dp(4);
            child.setLayoutParams(lp);
        }

        if (verticalFold) {
            root.setOrientation(LinearLayout.HORIZONTAL);
            Rect bounds = fold.getBounds();
            int hingeWidth = Math.max(1, bounds.width());
            foldSpacer.setVisibility(View.VISIBLE);
            foldSpacer.setLayoutParams(new LinearLayout.LayoutParams(
                    hingeWidth, ViewGroup.LayoutParams.MATCH_PARENT));
            chrome.setLayoutParams(new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.MATCH_PARENT, 0.36f));
            content.setLayoutParams(new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.MATCH_PARENT, 0.64f));
        } else if (sidePane) {
            root.setOrientation(LinearLayout.HORIZONTAL);
            foldSpacer.setVisibility(View.GONE);
            foldSpacer.setLayoutParams(new LinearLayout.LayoutParams(0, 0));
            chrome.setLayoutParams(new LinearLayout.LayoutParams(
                    dp(MscAdaptiveWindowPolicy.chromeWidthDp(widthDp)),
                    ViewGroup.LayoutParams.MATCH_PARENT));
            content.setLayoutParams(new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
        } else {
            root.setOrientation(LinearLayout.VERTICAL);
            chrome.setLayoutParams(new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT));
            if (horizontalFold) {
                Rect bounds = fold.getBounds();
                foldSpacer.setVisibility(View.VISIBLE);
                foldSpacer.setLayoutParams(new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        Math.max(1, bounds.height())));
            } else {
                foldSpacer.setVisibility(View.GONE);
                foldSpacer.setLayoutParams(new LinearLayout.LayoutParams(0, 0));
            }
            content.setLayoutParams(new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        }
        root.requestLayout();
    }

    private int dp(int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }
}
