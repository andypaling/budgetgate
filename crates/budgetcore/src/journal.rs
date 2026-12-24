use std::io;

use crate::ReservationId;

/// One state change. full resolved:
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Event<'a> {
    SetLimit {
        key: &'a str,
        limit: i64,
    },
    Reserve {
        id: ReservationId,
        key: &'a str,
        amount: i64,
    },
    Commit {
        id: ReservationId,
        actual: i64,
    },
    Release {
        id: ReservationId,
    },
}

/// Called by the store, under its lock, before each change is applied.
pub trait Journal: Send {
    fn record(&mut self, event: &Event<'_>) -> io::Result<()>;
}

/// For a store that keeps everything in memory only.
#[derive(Debug, Default)]
pub struct NoJournal;

impl Journal for NoJournal {
    fn record(&mut self, _event: &Event<'_>) -> io::Result<()> {
        Ok(())
    }
}
