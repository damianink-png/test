use std::{env, fs, path::PathBuf};
fn main() {
    for key in [
        "DSCOMPARE_PORTABLE_MANIFEST",
        "DSCOMPARE_PORTABLE_PAYLOAD",
        "DSCOMPARE_ICON",
    ] {
        println!("cargo:rerun-if-env-changed={key}");
    }
    let out = PathBuf::from(env::var("OUT_DIR").unwrap());
    let manifest = env::var("DSCOMPARE_PORTABLE_MANIFEST").ok();
    if let Some(path) = manifest {
        println!("cargo:rerun-if-changed={path}");
        fs::copy(path, out.join("manifest.json")).unwrap();
    } else {
        fs::write(
            out.join("manifest.json"),
            r#"{"version":"test","files":[]}"#,
        )
        .unwrap();
    }
    if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        println!("cargo:rerun-if-changed=../VERSION");
        let version = include_str!("../VERSION").trim();
        let parts: Vec<u16> = version.split('.')
            .map(|part| part.parse().expect("Invalid portable release version"))
            .collect();
        let [major, minor, patch] = parts.as_slice() else {
            panic!("Expected major.minor.patch in portable/VERSION");
        };
        let numeric = (u64::from(*major) << 48) | (u64::from(*minor) << 32)
            | (u64::from(*patch) << 16);
        let mut res = winres::WindowsResource::new();
        if let Ok(path) = env::var("DSCOMPARE_ICON") {
            res.set_icon(&path);
        }
        res.set("ProductName", "DS Compare Portable");
        res.set("FileDescription", "DS Compare · portable launcher");
        res.set("FileVersion", version);
        res.set("ProductVersion", version);
        res.set_version_info(winres::VersionInfo::FILEVERSION, numeric);
        res.set_version_info(winres::VersionInfo::PRODUCTVERSION, numeric);
        res.compile().unwrap();
    }
}
