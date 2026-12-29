use std::{collections::HashMap, path::Path};

/// Loads the newest postcode list that the national post office put in the drop folder.
pub fn load(path: &Path) -> csv::Result<HashMap<String, Zone>> {
    let mut out = HashMap::new();
    for row in csv::Reader::from_path(path)?.deserialize() {
        let z: Zone = row?;
        out.insert(z.postcode.clone(), z);
    }
    Ok(out)
}
