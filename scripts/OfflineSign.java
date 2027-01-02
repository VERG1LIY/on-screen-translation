import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.security.cert.X509Certificate;
import java.util.*;
import javax.swing.JFileChooser;
import javax.swing.filechooser.FileNameExtensionFilter;

/** Local Windows signing helper. Never opens network connections. */
class OfflineSign {
    static final String APK_HASH = "6b91cb00bad21b01d245f6a6ab8d6750921401ff652bd87eec119c9fa453e4d1";
    static final Path INPUT = Path.of("next-unsigned.apk");
    static final Path OUTPUT = Path.of("OST-Android.apk");
    static final Path RECEIPT = Path.of("signed.sha256");
    static final Map<String,String> HISTORY = Map.of(
        "1e1b5a154e0f35a0358edf48ba67ff6f852b711990d4d30e4f5cdfd64ae215ef","0.1 to 0.6",
        "edc4d3173fe73099b1085975df4a39daf94870e72b1386082e20389b1ef7b024","Preview 0.7.0",
        "3e9b1270de23d6e80a05f0833ccee0a2e96a9c055a394b183aa586321ebb6e60","Preview 0.8.0",
        "43c741f5c1ef3adc3aa45433591db3bec56abe5830ea2537fb5758c48a899719","Preview 0.8.1");
    static String sha(byte[] bytes) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }
    static void require(boolean valid, String why) {
        if (!valid) throw new IllegalArgumentException(why);
    }
    static Path localFile(Path path) throws Exception {
        Path p = path.toAbsolutePath().normalize();
        require(p.getRoot().toString().length()==3 && !p.getRoot().toString().startsWith("\\"), "Local disk required");
        require(Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS), "Select an existing local file");
        Path real = p.toRealPath();
        require(real.getRoot().toString().length()==3,"Use a local drive");
        require(!real.startsWith(Path.of("").toRealPath()), "Extract the signing kit to a different folder, separate from the key");
        for (String name : List.of("OneDrive","OneDriveCommercial","OneDriveConsumer","GITHUB_WORKSPACE")) {
            String root = System.getenv(name);
            if (root != null && !root.isBlank()) require(!real.startsWith(Path.of(root)), "Use a private local folder");
        }
        for (Path dir=real.getParent(); dir!=null; dir=dir.getParent()) {
            require(!Files.exists(dir.resolve(".git")), "Keep the key outside Git repositories");
            String part=String.valueOf(dir.getFileName()).toLowerCase(Locale.ROOT);
            require(!part.startsWith("onedrive") && !Set.of("dropbox","google drive","icloud drive","iclouddrive","yandexdisk").contains(part), "Use a non-synced folder");
        }
        return real;
    }
    static Path choose() throws Exception {
        var dialog = new JFileChooser(new File(System.getProperty("user.home")));
        dialog.setDialogTitle("Select existing OST signing key from a non-synced folder");
        dialog.setFileFilter(new FileNameExtensionFilter("Android KeyStore","jks","keystore","p12"));
        require(dialog.showOpenDialog(null)==JFileChooser.APPROVE_OPTION,"Cancelled");
        return localFile(dialog.getSelectedFile().toPath());
    }
    public static void main(String[] args) {
        try {
            boolean fixture = args.length==1 && "--fixture".equals(args[0]) && "true".equals(System.getenv("GITHUB_ACTIONS"));
            require(args.length==0 || fixture,"Unexpected arguments");
            require(sha(Files.readAllBytes(INPUT)).equals(APK_HASH),"Wrong unsigned APK");
            Files.deleteIfExists(RECEIPT);
            Console console = System.console();
            require(fixture || console!=null,"Run Sign-OST.cmd in a local console");
            Path keyPath = fixture ? localFile(Path.of(System.getenv("OST_FIXTURE"))) : choose();
            Path state = (fixture ? keyPath.getParent() : Path.of(System.getenv("LOCALAPPDATA"),"OST","signing"));
            Path pin = state.resolve("certificate.sha256");
            char[] password = fixture ? "fixture-store".toCharArray() : console.readPassword("Keystore password: ");
            require(password!=null && password.length>0,"Password required");
            try {
                KeyStore store = KeyStore.getInstance(keyPath.toFile(),password);
                var names = Collections.list(store.aliases());
                List<String> keys = new ArrayList<>();
                for (String n:names) if (store.isKeyEntry(n) && store.getCertificate(n) instanceof X509Certificate) keys.add(n);
                require(!keys.isEmpty(),"No Android signing keys found");
                int selected = 0;
                if (keys.size()>1) {
                    for(int i=0;i<keys.size();i++) System.out.println((i+1)+"  "+keys.get(i).replaceAll("[^a-zA-Z0-9._ -]","?"));
                    selected = fixture ? 0 : Integer.parseInt(console.readLine("Key number: "))-1;
                }
                String alias=keys.get(selected);
                var cert=(X509Certificate)store.getCertificate(alias);
                cert.checkValidity();
                String fingerprint=sha(cert.getEncoded());
                System.out.println("Certificate SHA-256: "+fingerprint);
                System.out.println("Previous releases: "+HISTORY.getOrDefault(fingerprint,"no match (new stable identity)"));
                if (Files.exists(pin)) require(Files.readString(pin).strip().equalsIgnoreCase(fingerprint),"Certificate mismatch. Use the original key.");
                if (!fixture) {
                    System.out.println("Public certificate subject: "+cert.getSubjectX500Principal());
                    require("SIGN".equals(console.readLine("Check the public identity. Type SIGN to sign locally: ")),"Cancelled");
                }
                Key key;
                try { key=store.getKey(alias,password); }
                catch (UnrecoverableKeyException e) {
                    char[] other=fixture ? "fixture-key".toCharArray() : console.readPassword("Separate key password: ");
                    require(other!=null,"Cancelled");
                    try { key=store.getKey(alias,other); } finally { Arrays.fill(other,'\0'); }
                }
                require(key instanceof PrivateKey,"A private key is required");
                var signer=new ApkSigner.SignerConfig.Builder("OST",(PrivateKey)key,List.of(cert)).build();
                Path tmp=Files.createTempFile(Path.of("."),"pending-", ".apk");
                try {
                    new ApkSigner.Builder(List.of(signer)).setInputApk(INPUT.toFile()).setOutputApk(tmp.toFile())
                        .setV1SigningEnabled(false).setV2SigningEnabled(true).setV3SigningEnabled(true)
                        .setV4SigningEnabled(false).build().sign();
                    var result=new ApkVerifier.Builder(tmp.toFile()).build().verify();
                    require(result.isVerified() && result.getSignerCertificates().equals(List.of(cert)),"Signature check failed");
                    Files.createDirectories(state);
                    if (!Files.exists(pin)) Files.writeString(pin,fingerprint,StandardOpenOption.CREATE_NEW);
                    Files.move(tmp, OUTPUT, StandardCopyOption.REPLACE_EXISTING);
                    Files.writeString(RECEIPT,sha(Files.readAllBytes(OUTPUT)),StandardOpenOption.CREATE_NEW);
                } finally { Files.deleteIfExists(tmp); }
            } finally { Arrays.fill(password,'\0'); }
            System.out.println("Verified OST-Android.apk. Nothing uploaded. Run Publish-OST.cmd separately.");
        } catch (Exception e) {
            System.err.println(e instanceof IllegalArgumentException ? e.getMessage() :
                "Signing failed. Check the original keystore, passwords, certificate and extracted runtime.");
            System.exit(1);
        }
    }
}
