use noodles_bgzf as bgzf;
use std::env;
use std::error::Error;
use std::fs::File;
use std::io::{self, Read, Write};

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = env::args_os().collect();
    if !(2..=4).contains(&args.len()) {
        return Err("usage: bless-noodles FILE [VIRTUAL_OFFSET [COUNT]]".into());
    }
    let number = |i: usize| -> Result<u64, Box<dyn Error>> {
        let s = args[i].to_str().ok_or("expected a decimal integer")?;
        Ok(s.parse()?)
    };
    let pos = if args.len() > 2 { number(2)? } else { 0 };
    let count = if args.len() > 3 { number(3)? } else { u64::MAX };
    let mut reader = bgzf::io::Reader::new(File::open(&args[1])?);
    if pos != 0 {
        reader.seek(bgzf::VirtualPosition::from(pos))?;
    }
    let mut out = io::stdout().lock();
    io::copy(&mut reader.take(count), &mut out)?;
    out.flush()?;
    Ok(())
}
