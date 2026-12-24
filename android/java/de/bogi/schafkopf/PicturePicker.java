package de.bogi.schafkopf;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ContentResolver;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.ImageDecoder;
import android.net.Uri;
import android.os.Build;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

import org.kivy.android.PythonActivity;

/**
 * Lets the player choose a picture and writes it to a file as PNG.
 *
 * Python only waits for that file (system/gui/pictures.py). It can't be called
 * back: it stands still while another app is in front, and Android delivers the
 * answer before it wakes up again, so both would wait for each other.
 */
public final class PicturePicker implements PythonActivity.ActivityResultListener {
    private static final int REQUEST = 0x5AF;
    private static final int LONGEST_SIDE = 1024;
    private static PicturePicker listener;

    private final ContentResolver resolver;
    private String path;

    private PicturePicker(ContentResolver resolver) {
        this.resolver = resolver;
    }

    public static void open(final Activity activity, final String path) {
        activity.runOnUiThread(() -> {
            if (listener == null) {
                listener = new PicturePicker(activity.getApplicationContext().getContentResolver());
                ((PythonActivity) activity).registerActivityResultListener(listener);
            }
            listener.path = path;
            Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
            intent.setType("image/*");
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            try {
                activity.startActivityForResult(intent, REQUEST);
            } catch (ActivityNotFoundException error) {
                Log.w("python", "There is no app to choose a picture with", error);
            }
        });
    }

    @Override
    public void onActivityResult(int request, int result, Intent data) {
        if (request != REQUEST || result != Activity.RESULT_OK || data == null) {
            return;
        }
        final Uri uri = data.getData();
        final String target = path;
        if (uri != null) {
            new Thread(() -> deliver(uri, new File(target))).start();
        }
    }

    /** An empty file tells that the picture can't be read. */
    private void deliver(Uri uri, File target) {
        File unfinished = new File(target.getPath() + ".tmp");
        try (OutputStream out = new FileOutputStream(unfinished)) {
            Bitmap picture = read(uri);
            if (picture != null) {
                picture.compress(Bitmap.CompressFormat.PNG, 100, out);
            }
        } catch (IOException | RuntimeException error) {
            Log.w("python", "The picture can't be read", error);
        }
        unfinished.renameTo(target);
    }

    private Bitmap read(Uri uri) throws IOException {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            return ImageDecoder.decodeBitmap(
                ImageDecoder.createSource(resolver, uri),
                (decoder, info, source) -> {
                    int longest = Math.max(info.getSize().getWidth(), info.getSize().getHeight());
                    decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                    decoder.setTargetSampleSize(Math.max(1, longest / LONGEST_SIDE));
                });
        }
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        try (InputStream in = resolver.openInputStream(uri)) {
            BitmapFactory.decodeStream(in, null, options);
        }
        int longest = Math.max(options.outWidth, options.outHeight);
        options.inSampleSize = Math.max(1, longest / LONGEST_SIDE);
        options.inJustDecodeBounds = false;
        try (InputStream in = resolver.openInputStream(uri)) {
            return BitmapFactory.decodeStream(in, null, options);
        }
    }
}
