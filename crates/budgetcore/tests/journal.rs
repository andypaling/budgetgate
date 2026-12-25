use std::{
    io,
    sync::{
        Arc, Mutex,
        atomic::{self, AtomicBool},
    },
};

use budgetcore::{BudgetError, BudgetStore, BudgetView, Event, Journal, Store};

/// For a store which writes to durable storage
#[derive(Default, Clone)]
pub struct RecordingJournal {
    events: Arc<Mutex<Vec<String>>>,
}

impl RecordingJournal {
    fn events(&self) -> Vec<String> {
        self.events.lock().unwrap().clone()
    }
}

impl Journal for RecordingJournal {
    fn record(&mut self, event: &Event<'_>) -> io::Result<()> {
        let name = match event {
            Event::SetLimit { .. } => "set_limit",
            Event::Reserve { .. } => "reserve",
            Event::Commit { .. } => "commit",
            Event::Release { .. } => "release",
        };
        self.events.lock().unwrap().push(name.to_owned());
        Ok(())
    }
}

#[derive(Clone, Default)]
struct FailSwitch {
    fail: Arc<AtomicBool>,
}

impl FailSwitch {
    fn start_failing(&self) {
        self.fail.store(true, atomic::Ordering::SeqCst);
    }
}

impl Journal for FailSwitch {
    fn record(&mut self, _event: &Event<'_>) -> io::Result<()> {
        if self.fail.load(atomic::Ordering::SeqCst) {
            return Err(io::Error::other("some disk error"));
        }
        Ok(())
    }
}

#[test]
fn each_change_is_recorded_once_in_order() {
    let journal = RecordingJournal::default();
    let store = Store::with_journal(journal.clone());

    store.set_limit("key", 10).unwrap();

    let res_id_1 = store.reserve("key", 3).unwrap();
    let res_id_2 = store.reserve("key", 5).unwrap();

    store.commit(res_id_1, 3).unwrap();
    store.release(res_id_2).unwrap();

    assert_eq!(
        store.view("key").unwrap(),
        BudgetView {
            limit: 10,
            used: 3,
            committed: 3,
            reserved: 0
        }
    );
    assert_eq!(
        *journal.events(),
        ["set_limit", "reserve", "reserve", "commit", "release",]
    )
}

#[test]
fn rejected_changes_are_not_recorded() {
    let journal = RecordingJournal::default();
    let store = Store::with_journal(journal.clone());
    store.set_limit("key", 10).unwrap();
    let id = store.reserve("key", 5).unwrap();

    // Each of these fails its check, so the store must not record it.
    assert!(store.set_limit("key", -1).is_err()); // negative limit
    assert!(store.reserve("key", 6).is_err()); // more than the 5 left
    assert!(store.reserve("missing", 1).is_err()); // no limit for this key
    assert!(store.commit(id, 6).is_err()); // actual > the 5 reserved
    store.release(id).unwrap();
    assert!(store.release(id).is_err()); // already released

    assert_eq!(journal.events(), ["set_limit", "reserve", "release"]);
}

#[test]
fn failed_record_changes_nothing() {
    let journal = FailSwitch::default();
    let store = Store::with_journal(journal.clone());

    store.set_limit("key", 10).unwrap();
    let id = store.reserve("key", 4).unwrap();
    let before = store.view("key").unwrap();

    journal.start_failing();

    assert!(matches!(
        store.set_limit("key", 99),
        Err(BudgetError::Storage(_))
    ));
    assert!(matches!(
        store.reserve("key", 1),
        Err(BudgetError::Storage(_))
    ));
    assert!(matches!(store.commit(id, 3), Err(BudgetError::Storage(_))));
    assert!(matches!(store.release(id), Err(BudgetError::Storage(_))));
    assert_eq!(store.view("key").unwrap(), before);
}

#[test]
fn failed_set_limit_does_not_create_the_budget() {
    let journal = FailSwitch::default();
    let store = Store::with_journal(journal.clone());
    journal.start_failing();

    assert!(matches!(
        store.set_limit("new", 5),
        Err(BudgetError::Storage(_))
    ));
    assert_eq!(
        store.view("new"),
        Err(BudgetError::UnknownKey("new".to_owned()))
    );
}
