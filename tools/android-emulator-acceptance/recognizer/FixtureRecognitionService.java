package xyz.fenever.qa.recognizer;

import android.content.Intent;
import android.os.Bundle;
import android.os.RemoteException;
import android.speech.RecognitionService;
import java.util.ArrayList;

/** A test-only recognizer that never accesses the microphone or network and never
 * returns speech. Hold stays observable until release/cancel. Not packaged in Fenver. */
public final class FixtureRecognitionService extends RecognitionService {
    @Override protected void onStartListening(Intent intent, Callback callback) {
        try {
            callback.readyForSpeech(new Bundle());
            callback.beginningOfSpeech();
        } catch (RemoteException ignored) { }
    }
    @Override protected void onStopListening(Callback callback) {
        Bundle result = new Bundle();
        result.putStringArrayList("results_recognition", new ArrayList<String>());
        try { callback.results(result); } catch (RemoteException ignored) { }
    }
    @Override protected void onCancel(Callback callback) { }
}
