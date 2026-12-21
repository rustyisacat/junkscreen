package io.github.rustyisacat.junkscreen;

import android.media.MediaCodec;
import android.media.MediaFormat;
import android.view.Surface;
import java.io.IOException;
import java.nio.ByteBuffer;

/** The tablet's video chip drawing our H.264 onto a surface. One per connection. */
final class Screen {
    private final MediaCodec codec;
    private final ByteBuffer[] inputs;
    private final Thread drain;
    private volatile boolean running = true, broken;

    @SuppressWarnings("deprecation")
    Screen(Surface surface, int width, int height) throws IOException {
        codec = MediaCodec.createDecoderByType("video/avc");
        codec.configure(MediaFormat.createVideoFormat("video/avc", width, height), surface, null, 0);
        codec.start();
        inputs = codec.getInputBuffers();
        drain = new Thread() {
            public void run() {
                MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
                try {
                    while (running) {
                        int i = codec.dequeueOutputBuffer(info, 10000);
                        if (i >= 0) codec.releaseOutputBuffer(i, true);
                    }
                } catch (IllegalStateException e) {
                    broken = true;
                }
            }
        };
        drain.start();
    }

    void feed(byte[] data) throws IOException {
        if (broken) throw new IOException("decoder stopped");
        int i = codec.dequeueInputBuffer(1000000);
        if (i < 0 || data.length > inputs[i].capacity()) throw new IOException("decoder stuck");
        inputs[i].clear();
        inputs[i].put(data);
        codec.queueInputBuffer(i, 0, data.length, System.nanoTime() / 1000, 0);
    }

    void release() {
        running = false;
        try { drain.join(1000); } catch (InterruptedException ignored) { }
        try {
            codec.stop();
        } catch (IllegalStateException ignored) {
        } finally {
            codec.release();
        }
    }
}
