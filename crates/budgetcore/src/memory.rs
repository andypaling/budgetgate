use std::{
    collections::HashMap,
    sync::{Mutex, MutexGuard, PoisonError},
};

use uuid::Uuid;

use crate::{
    journal::{Event, Journal, NoJournal},
    store::{BudgetError, BudgetStore, BudgetView, ReservationId},
};

#[derive(Debug, Default)]
struct State {
    budgets: HashMap<String, Budget>,
    reservations: HashMap<ReservationId, Reservation>,
}

impl State {
    fn budget(&self, key: &str) -> Result<&Budget, BudgetError> {
        self.budgets
            .get(key)
            .ok_or_else(|| BudgetError::UnknownKey(key.to_owned()))
    }

    fn budget_mut(&mut self, key: &str) -> Result<&mut Budget, BudgetError> {
        self.budgets
            .get_mut(key)
            .ok_or_else(|| BudgetError::UnknownKey(key.to_owned()))
    }

    fn issue_id(&self) -> ReservationId {
        loop {
            let id = ReservationId(Uuid::new_v4());
            if !self.reservations.contains_key(&id) {
                return id;
            }
        }
    }
}

/// What a live reservation holds on part of a budget.
#[derive(Debug)]
struct Reservation {
    key: String,
    amount: i64,
}

/// The budget state and its journal, locked together so every change is
/// recorded and applied under one lock.
#[derive(Debug)]
struct Inner<J> {
    state: State,
    journal: J,
}

pub struct Store<J: Journal> {
    inner: Mutex<Inner<J>>,
}

/// A store that keeps everything in memory only.
pub type InMemoryStore = Store<NoJournal>;

impl Store<NoJournal> {
    pub fn new() -> Self {
        Self::with_journal(NoJournal)
    }
}

impl Default for Store<NoJournal> {
    fn default() -> Self {
        Self::new()
    }
}

impl<J: Journal> Store<J> {
    pub fn with_journal(journal: J) -> Self {
        Self {
            inner: Mutex::new(Inner {
                state: State::default(),
                journal,
            }),
        }
    }

    /// Lock the store. If another thread panicked while holding the lock,
    /// carry on anyway - every change is checked before its applied, so a
    /// panic can't leave the state half-undated.
    fn lock(&self) -> MutexGuard<'_, Inner<J>> {
        self.inner.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

/// Turn a journal io error into a BudgetError.
fn storage_error(err: std::io::Error) -> BudgetError {
    BudgetError::Storage(err.to_string())
}

impl<J: Journal> BudgetStore for Store<J> {
    fn set_limit(&self, key: &str, limit: i64) -> Result<(), BudgetError> {
        if limit < 0 {
            return Err(BudgetError::InvalidAmount);
        }
        let Inner { state, journal } = &mut *self.lock();

        journal
            .record(&Event::SetLimit { key, limit })
            .map_err(storage_error)?;

        state
            .budgets
            .entry(key.to_owned())
            .and_modify(|b| b.limit = limit)
            .or_insert(Budget {
                limit,
                committed: 0,
                reserved: 0,
            });

        Ok(())
    }

    fn reserve(&self, key: &str, amount: i64) -> Result<ReservationId, BudgetError> {
        let Inner { state, journal } = &mut *self.lock();

        state.budget(key)?.check_reserve(amount)?;
        let id = state.issue_id();

        journal
            .record(&Event::Reserve { id, key, amount })
            .map_err(storage_error)?;

        state.budget_mut(key)?.apply_reserve(amount);

        state.reservations.insert(
            id,
            Reservation {
                key: key.to_owned(),
                amount,
            },
        );
        Ok(id)
    }

    fn commit(&self, id: ReservationId, actual: i64) -> Result<(), BudgetError> {
        let Inner { state, journal } = &mut *self.lock();

        let reservation = state
            .reservations
            .get(&id)
            .ok_or(BudgetError::UnknownReservation(id))?;

        let budget = state
            .budgets
            .get_mut(&reservation.key)
            .expect("held reservation's budget must exist");

        budget.check_commit(reservation.amount, actual)?;

        journal
            .record(&Event::Commit { id, actual })
            .map_err(storage_error)?;

        budget.apply_commit(reservation.amount, actual);
        state.reservations.remove(&id);
        Ok(())
    }

    fn release(&self, id: ReservationId) -> Result<(), BudgetError> {
        let Inner { state, journal } = &mut *self.lock();

        if !state.reservations.contains_key(&id) {
            return Err(BudgetError::UnknownReservation(id));
        }

        journal
            .record(&Event::Release { id })
            .map_err(storage_error)?;

        let reservation = state.reservations.remove(&id).expect("checked above");
        state
            .budget_mut(&reservation.key)
            .expect("held reservation's budget must exist")
            .release(reservation.amount);
        Ok(())
    }

    fn view(&self, key: &str) -> Result<BudgetView, BudgetError> {
        self.lock()
            .state
            .budgets
            .get(key)
            .map(Budget::to_view)
            .ok_or_else(|| BudgetError::UnknownKey(key.to_owned()))
    }
}

#[derive(Debug)]
struct Budget {
    limit: i64,
    committed: i64,
    reserved: i64,
}

impl Budget {
    /// Committed plus reserved - can't overflow
    fn used(&self) -> i64 {
        self.committed
            .checked_add(self.reserved)
            .expect("committed + reserved overflowed i64")
    }

    fn available(&self) -> i64 {
        (self.limit - self.used()).max(0)
    }

    fn to_view(&self) -> BudgetView {
        BudgetView {
            limit: self.limit,
            used: self.used(),
            committed: self.committed,
            reserved: self.reserved,
        }
    }

    fn check_reserve(&self, amount: i64) -> Result<(), BudgetError> {
        if amount <= 0 {
            return Err(BudgetError::InvalidAmount);
        }
        let available = self.available();
        if amount > available {
            return Err(BudgetError::Exceeded {
                requested: amount,
                available,
            });
        }
        Ok(())
    }

    fn apply_reserve(&mut self, amount: i64) {
        debug_assert!(
            amount > 0 && amount <= self.available(),
            "apply_reserve({amount}) without a passing check_reserve"
        );
        self.reserved += amount
    }

    fn check_commit(&self, amount: i64, actual: i64) -> Result<(), BudgetError> {
        if !(0..=amount).contains(&actual) {
            return Err(BudgetError::InvalidAmount);
        }

        Ok(())
    }

    fn apply_commit(&mut self, amount: i64, actual: i64) {
        debug_assert!(
            amount <= self.reserved,
            "commit of {amount}, but only {} reserved",
            self.reserved
        );

        self.reserved -= amount;
        self.committed += actual;
    }

    fn release(&mut self, amount: i64) {
        debug_assert!(
            amount <= self.reserved,
            "release of {amount} but only {} reserved",
            self.reserved
        );
        self.reserved -= amount;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn get_budget(limit: i64, committed: i64, reserved: i64) -> Budget {
        Budget {
            limit,
            committed,
            reserved,
        }
    }

    #[test]
    fn available_clamps_to_zero_when_over_limit() {
        // Example state after `set_limit` lowered the limit below current usage
        let budget = get_budget(10, 8, 4);
        assert_eq!(budget.used(), 12);
        assert_eq!(budget.available(), 0);
    }

    #[test]
    fn available_is_limit_minus_used() {
        let budget = get_budget(10, 4, 4);
        assert_eq!(budget.available(), 2);
        assert_eq!(budget.used(), 8)
    }

    #[test]
    fn reserve_succeeds_on_exact_fit() {
        let mut budget = get_budget(10, 0, 0);
        assert_eq!(budget.check_reserve(10), Ok(()));
        budget.apply_reserve(10);
        assert_eq!(budget.reserved, 10);
    }

    #[test]
    fn reserve_fails_one_over_available() {
        let budget = get_budget(10, 0, 0);
        assert_eq!(
            budget.check_reserve(11),
            Err(BudgetError::Exceeded {
                requested: 11,
                available: 10
            })
        )
    }

    #[test]
    fn try_reserve_rejects_zero() {
        let budget = get_budget(10, 4, 4);

        let pre_change_budget_view = budget.to_view();
        let res = budget.check_reserve(0);
        let post_change_budget_view = budget.to_view();

        assert_eq!(res, Err(BudgetError::InvalidAmount));
        assert_eq!(pre_change_budget_view, post_change_budget_view)
    }

    #[test]
    fn try_reserve_rejects_negative() {
        let budget = get_budget(10, 4, 4);

        let pre_change_budget_view = budget.to_view();
        let res = budget.check_reserve(-1);
        let post_change_budget_view = budget.to_view();

        assert_eq!(res, Err(BudgetError::InvalidAmount));
        assert_eq!(pre_change_budget_view, post_change_budget_view)
    }

    #[test]
    fn try_commit_full_moves_reserved_to_committed() {
        let mut budget = get_budget(10, 5, 5);
        assert_eq!(budget.check_commit(5, 5), Ok(()));
        budget.apply_commit(5, 5);
        assert_eq!(budget.reserved, 0);
        assert_eq!(budget.committed, 10);
        assert_eq!(budget.available(), 0);
    }

    #[test]
    fn try_commit_partial_frees_the_remainder() {
        let mut budget = get_budget(10, 5, 5);
        assert_eq!(budget.check_commit(5, 3), Ok(()));
        budget.apply_commit(5, 3);
        assert_eq!(budget.reserved, 0);
        assert_eq!(budget.committed, 8);
        assert_eq!(budget.available(), 2);
    }

    #[test]
    fn try_commit_zero_frees_everything() {
        let mut budget = get_budget(10, 0, 8);
        assert_eq!(budget.check_commit(3, 0), Ok(()));
        budget.apply_commit(3, 0);
        assert_eq!(budget.reserved, 5);
        assert_eq!(budget.committed, 0);
    }

    #[test]
    fn try_commit_rejects_actual_over_amount() {
        let budget = get_budget(10, 5, 5);
        assert_eq!(budget.check_commit(5, 6), Err(BudgetError::InvalidAmount));
    }

    #[test]
    fn try_commit_rejects_negative_actual() {
        let budget = get_budget(10, 5, 5);
        assert_eq!(budget.check_commit(5, -1), Err(BudgetError::InvalidAmount));
    }

    #[test]
    fn release_frees_full_amount() {
        let mut budget = get_budget(10, 5, 5);
        budget.release(5);
        assert_eq!(budget.reserved, 0);
        assert_eq!(budget.committed, 5);
        assert_eq!(budget.available(), 5);
    }
}
