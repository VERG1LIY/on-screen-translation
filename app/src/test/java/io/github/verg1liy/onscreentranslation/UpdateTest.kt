package io.github.verg1liy.onscreentranslation

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class UpdateTest {
    private val id = "io.github.verg1liy.onscreentranslation"
    private fun release(tag: String, name: String, digest: String = "sha256:" + "a".repeat(64)) =
        JSONObject().put("tag_name", tag).put("assets", JSONArray().put(JSONObject()
            .put("id", 1).put("size", 120).put("state", "uploaded")
            .put("digest", digest).put("name", name)))

    @Test fun previewSuffixAndPackageIsolation() {
        val releases = JSONArray().put(release("v0.8.1","OST-Android-preview.apk"))
        assertEquals("v0.8.1", GithubUpdates.selectUpdate(releases,"0.8.0-preview","$id.preview")?.tag)
        assertNull(GithubUpdates.selectUpdate(releases,"0.8.0",id))
        assertNull(GithubUpdates.selectUpdate(releases,"0.8.0","$id.ost"))
        assertNull(GithubUpdates.selectUpdate(releases,"0.8.1-preview","$id.preview"))
    }

    @Test fun correctedAndroidRelease() {
        val releases = JSONArray().put(release("v0.8.1-android.1","OST-Android.apk"))
        assertEquals("v0.8.1-android.1", GithubUpdates.selectUpdate(releases,"0.8.0","$id.ost")?.tag)
        assertNull(GithubUpdates.selectUpdate(releases,"0.8.1","$id.ost"))
    }

    @Test fun stableOnly() {
        val name = "OST-Android.apk"
        val releases = JSONArray().put(release("v1.0.0",name).put("draft",true))
            .put(release("v1.1.0",name).put("prerelease",true))
            .put(release("v0.9.9",name,""))
            .put(release("v0.9.2","OST.exe"))
            .put(release("v0.8.10",name)).put(release("v0.8.9",name))
        assertEquals("v0.8.10", GithubUpdates.selectUpdate(releases,"0.8.8","$id.ost")?.tag)
        assertNull(GithubUpdates.selectUpdate(releases,"0.8.10","$id.ost"))
    }
}
