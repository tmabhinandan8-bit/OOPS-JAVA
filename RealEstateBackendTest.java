/**
 * Lightweight zero-dependency unit test suite for RealEstateBackend.
 * Compile & run:
 *   javac -encoding UTF-8 -d out RealEstateBackend.java RealEstateBackendTest.java
 *   java -cp out RealEstateBackendTest
 */
public class RealEstateBackendTest {

    private static int passed = 0;
    private static int failed = 0;

    private static void assertTrue(String name, boolean condition) {
        if (condition) {
            passed++;
            System.out.println("[PASS] " + name);
        } else {
            failed++;
            System.err.println("[FAIL] " + name);
        }
    }

    private static void assertEquals(String name, String expected, String actual) {
        boolean ok = (expected == null && actual == null) || (expected != null && expected.equals(actual));
        if (ok) {
            passed++;
            System.out.println("[PASS] " + name);
        } else {
            failed++;
            System.err.println("[FAIL] " + name + " | expected=" + expected + " actual=" + actual);
        }
    }

    public static void main(String[] args) {
        // 1. CORS origin should not default to wildcard '*'
        String cors = RealEstateBackend.resolveCorsOrigin();
        assertTrue("CORS origin is non-empty", cors != null && !cors.isEmpty());
        assertTrue("CORS origin is not wildcard '*'", !"*".equals(cors));

        // 2. PasswordUtil hashing & verification
        String salt1 = RealEstateBackend.PasswordUtil.generateSalt();
        String salt2 = RealEstateBackend.PasswordUtil.generateSalt();
        assertTrue("Generated salts are unique", !salt1.equals(salt2));
        String hash = RealEstateBackend.PasswordUtil.hashPassword("Password@123", salt1);
        assertTrue("Password verification succeeds for matching password",
                RealEstateBackend.PasswordUtil.verifyPassword("Password@123", salt1, hash));
        assertTrue("Password verification rejects wrong password",
                !RealEstateBackend.PasswordUtil.verifyPassword("WrongPass!", salt1, hash));

        // 3. Seeded plot 135 should have no stock fallback video URL
        RealEstateBackend.InMemoryStore store = RealEstateBackend.InMemoryStore.getInstance();
        RealEstateBackend.Property plot135 = store.properties.get(135);
        assertTrue("Seeded property 135 exists", plot135 != null);
        if (plot135 != null) {
            String resolved = RealEstateBackend.resolveVideoUrl(plot135);
            assertEquals("resolveVideoUrl returns empty string when unset", "", resolved);
            assertTrue("resolveVideoUrl never returns Pexels stock fallback",
                    !resolved.contains("pexels.com"));
        }

        // 4. resolveVideoUrl preserves explicit custom MP4 URL
        RealEstateBackend.Plot customPlot = new RealEstateBackend.Plot();
        customPlot.setVideoUrl("  /uploads/videos/prop_135.mp4  ");
        assertEquals("resolveVideoUrl trims explicit video URL",
                "/uploads/videos/prop_135.mp4", RealEstateBackend.resolveVideoUrl(customPlot));

        // 5. resolveModel3dUrl returns empty string when property has no 3D model
        RealEstateBackend.Plot emptyModelPlot = new RealEstateBackend.Plot();
        assertEquals("resolveModel3dUrl returns empty string when unset",
                "", RealEstateBackend.resolveModel3dUrl(emptyModelPlot));
        assertEquals("resolveModel3dFormat returns empty string when unset",
                "", RealEstateBackend.resolveModel3dFormat(emptyModelPlot));

        // 6. resolveModel3dUrl preserves explicit 3D model URL
        customPlot.setModel3dUrl("  /models/modern_home.glb  ");
        assertEquals("resolveModel3dUrl trims explicit model URL",
                "/models/modern_home.glb", RealEstateBackend.resolveModel3dUrl(customPlot));

        System.out.println("\nSummary: " + passed + " passed, " + failed + " failed.");
        if (failed > 0) {
            System.exit(1);
        }
    }
}
