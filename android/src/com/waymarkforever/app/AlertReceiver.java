package com.waymarkforever.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Shows one away alert when its time comes (only this app can send it: not exported). */
public class AlertReceiver extends BroadcastReceiver {
    static final String ACTION = "com.waymarkforever.app.ALERT";

    @Override
    public void onReceive(Context c, Intent i) {
        if (!ACTION.equals(i.getAction())) return;
        Alerts.show(c, i.getIntExtra("n", 0), i.getStringExtra("title"), i.getStringExtra("text"));
    }
}
