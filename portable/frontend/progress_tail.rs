use serde_json::Value;
use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom};
use std::path::Path;

pub fn read(path: &Path, count: usize) -> io::Result<String> {
    read_counted(path, count).map(|(text, _)| text)
}

fn read_counted(path: &Path, count: usize) -> io::Result<(String, u64)> {
    let tail = scan(path, count)?;
    let text = String::from_utf8_lossy(&tail.bytes[tail.first_line..]);
    Ok((text.into_owned(), tail.bytes.len() as u64))
}

/// The native job snapshot needs the parsed records, newest first.
pub(crate) fn values(path: &Path, count: usize) -> io::Result<Vec<Value>> {
    scan(path, count).map(|tail| tail.events)
}

#[derive(Default)]
struct Tail {
    bytes: Vec<u8>,
    first_line: usize,
    events: Vec<Value>,
}

fn scan(path: &Path, count: usize) -> io::Result<Tail> {
    let mut tail = Tail::default();
    if count == 0 {
        return Ok(tail);
    }

    let mut file = File::open(path)?;
    let mut offset = file.metadata()?.len();
    let mut block = 8192_u64;
    while offset > 0 {
        let size = offset.min(block) as usize;
        offset -= size as u64;
        file.seek(SeekFrom::Start(offset))?;
        let mut chunk = Vec::with_capacity(size + tail.bytes.len());
        chunk.resize(size, 0);
        file.read_exact(&mut chunk)?;

        // Only a prefix of the previous block is still incomplete. Leave
        // earlier bytes pending until we find a newline or the start of file.
        // This is also safe for UTF-8 characters split across two blocks.
        let end = size + tail.first_line;
        tail.first_line = if offset == 0 {
            0
        } else {
            chunk.iter().position(|&b| b == b'\n').map_or(end, |i| i + 1)
        };
        chunk.extend_from_slice(&tail.bytes);
        tail.bytes = chunk;
        let fresh = String::from_utf8_lossy(&tail.bytes[tail.first_line..end]);
        for line in fresh.lines().rev() {
            if let Ok(value) = serde_json::from_str(line) {
                tail.events.push(value);
                if tail.events.len() == count {
                    return Ok(tail);
                }
            }
        }
        block = block.saturating_mul(2);
    }
    Ok(tail)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn valid(text: &str) -> Vec<serde_json::Value> {
        text.lines().rev().filter_map(|s| serde_json::from_str(s).ok()).take(100).collect()
    }
    #[test]
    fn tail_matches_full_reader_and_reads_less_data() {
        let path = std::env::temp_dir().join(format!("dscompare-tail-large-{}.jsonl", std::process::id()));
        let full = (0..10000).map(|i| format!("{{\"tekst\":\"Zażółć gęślą {i}\"}}\r\n")).collect::<String>();
        std::fs::write(&path, &full).unwrap();
        let (tail, bytes) = read_counted(&path, 100).unwrap();
        assert_eq!(valid(&tail), valid(&full));
        assert!(bytes < full.len() as u64 / 10);
        std::fs::remove_file(path).unwrap();
    }
    #[test]
    fn malformed_and_partial_lines_do_not_hide_valid_history() {
        let path = std::env::temp_dir().join(format!("dscompare-tail-partial-{}.jsonl", std::process::id()));
        let mut full = (0..300).map(|i| format!("{{\"tekst\":\"Łódź {i}\"}}\ninvalid\n")).collect::<String>();
        full.push_str("{\"tekst\":\"unfinished");
        std::fs::write(&path, &full).unwrap();
        assert_eq!(valid(&read(&path, 100).unwrap()), valid(&full));
        std::fs::write(&path, "").unwrap();
        assert_eq!(read(&path, 100).unwrap(), "");
        std::fs::remove_file(path).unwrap();
    }
    #[test]
    fn long_single_unicode_event_is_preserved() {
        let path = std::env::temp_dir().join(format!("dscompare-tail-long-{}.jsonl", std::process::id()));
        let full = serde_json::json!({"tekst": "ż".repeat(25000)}).to_string();
        std::fs::write(&path, &full).unwrap();
        let (tail, bytes) = read_counted(&path, 100).unwrap();
        assert_eq!(valid(&tail), valid(&full));
        assert_eq!(bytes, full.len() as u64);
        std::fs::remove_file(path).unwrap();
    }

}
