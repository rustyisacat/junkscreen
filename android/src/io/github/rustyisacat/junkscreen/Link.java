package io.github.rustyisacat.junkscreen;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.security.MessageDigest;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** One TLS connection to the computer, trusting only the pinned certificate. */
final class Link {
    static final int HELLO = 1, TOUCH = 2;
    static final int OK = 1, VIDEO = 2, NO = 3;

    static final class Changed extends IOException {}

    static final class Message {
        final int type;
        final byte[] body;
        Message(int type, byte[] body) { this.type = type; this.body = body; }
    }

    private final SSLSocket socket;
    private final DataInputStream in;
    private final DataOutputStream out;
    private String seen;
    private boolean mismatch;

    /** The handshake fails before anything is sent if the certificate is not the pinned one. */
    Link(String host, int port, final String pin) throws IOException {
        SSLSocket made = null;
        try {
            SSLContext context = SSLContext.getInstance("TLS");
            context.init(null, new TrustManager[] { new X509TrustManager() {
                public void checkClientTrusted(X509Certificate[] c, String a) throws CertificateException {
                    throw new CertificateException();
                }
                public void checkServerTrusted(X509Certificate[] chain, String a) throws CertificateException {
                    seen = sha256(chain[0]);
                    if (pin != null && !pin.equals(seen)) {
                        mismatch = true;
                        throw new CertificateException("certificate changed");
                    }
                }
                public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            } }, null);
            Socket raw = new Socket();
            raw.connect(new InetSocketAddress(host, port), 5000);
            raw.setTcpNoDelay(true);
            made = (SSLSocket) context.getSocketFactory().createSocket(raw, host, port, true);
            made.setSoTimeout(5000);
            made.startHandshake();
        } catch (IOException e) {
            if (mismatch) throw new Changed();
            throw e;
        } catch (java.security.GeneralSecurityException e) {
            throw new IOException(e);
        }
        socket = made;
        in = new DataInputStream(new BufferedInputStream(socket.getInputStream(), 1 << 16));
        out = new DataOutputStream(new java.io.BufferedOutputStream(socket.getOutputStream(), 8192)); // one record a message
    }

    private static String sha256(X509Certificate cert) throws CertificateException {
        try {
            StringBuilder text = new StringBuilder();
            for (byte b : MessageDigest.getInstance("SHA-256").digest(cert.getEncoded())) {
                text.append(String.format("%02x", b & 255));
            }
            return text.toString();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new CertificateException(e);
        }
    }

    String certSha256() { return seen; }

    Message read() throws IOException {
        int type = in.readUnsignedByte();
        int size = in.readInt();
        if (size < 0 || size > 4 << 20) throw new IOException("bad length");
        byte[] body = new byte[size];
        in.readFully(body);
        return new Message(type, body);
    }

    synchronized void send(int type, byte[] body) throws IOException {
        out.writeByte(type);
        out.writeInt(body.length);
        out.write(body);
        out.flush();
    }

    void close() {
        try { socket.close(); } catch (IOException ignored) { }
    }
}
