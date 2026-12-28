# Implementation Plan: Custom-Range Statistics and Same-Day Investments

## 1. Goals

* Let the user choose exactly which investments appear in custom-range
  statistics, including the transactions list and both clipboard exports.
* Replace the two side-by-side category lists with three tabs in the shared
  picker. Search should offer the same tabs and start with all categories selected.
* Apply investment operations on the same date in **entry order**, including
  existing records. A revaluation sets the value at that point, not at midnight.

This supersedes the same-day ordering rule in [Investments](./investments.md).
Keep the [existing percentage and net-result rules](./expense%20and%20net%20income%20percentages.md).
No database migration, new date fields or manual ordering controls are needed.

## 2. Compact category picker

`CategoriesSelectionByType` in `GUI/ComplexWidgets/categories_select_by_type.py`
currently skips investments. Replace its two columns with a centered `QTabWidget`
in the same space. Keep one combined selection list visible above it, not a
fourth tab. The user chooses a type first, then adds or removes categories.

```text
            1. Salary (Income)
            2. Bonds (Investments)

        Income | Expenses | [Investments]
             [Add all]  [Remove all]
        Bonds             [Add] [Remove]
        Index fund        [Add] [Remove]

             [From date]  [To date]
                 [Statistics]
```

* Build the three pages from `CategoryType` in main-window order. Show one
  scrollable category list at a time. Use the shared plain-text
  [WrappingLabel](../DesktopQtToolkit/default_label.py) for names. Wrap at
  word boundaries first, then within words too wide for the available space.
  Keep the original text intact for selections, lookups and reports. Use the
  same label for category headers, position rows and previews, dialog titles,
  account names and pending reminder names. Keep bulk buttons reachable
  without scrolling.
  Do not reserve space for hidden pages.
* Keep one selection keyed by category ID, independent of the active tab.
  Switching tabs never changes it. Each row enables only its applicable action;
  **Add all** and **Remove all** affect only the active type, even after repeated
  clicks. Use category IDs and types, not translated button text, to find rows.
* On repopulation, clear the rows, widget references, selections and summary
  before loading the current account. Keep all three tabs; disable bulk actions
  on empty pages. Replace `get_selected_income_and_expense_categories()` with a
  typed result with `incomes`, `expenses` and `investments` fields.
* **Custom range** starts empty. Keep the date inputs and Statistics button
  below the picker in `GUI/windows/statistics.py`. Returning from the results
  preserves the current choices; opening a fresh picker resets them.
* **Search** starts with all three types selected. In `AppManagement/search.py`
  initialize the selection directly, without clicking hidden buttons. Update
  `GUI/windows/search.py` to size the tabbed picker instead of two named scroll
  areas. Keep the results toggle, operation labels and income/expense sums:
  matched investments count as results but do not contribute to either sum.
  A blank amount skips the value filter. A typed `0` is a valid criterion
  even without a name: `= 0` finds revaluations to zero, not withdrawals
  that leave a zero balance.
* Refresh both pickers in `AppManagement/language.py`. Reuse the main-window
  type labels, investment operation names and existing selection actions.
  Check English, Ukrainian and Polish, both themes and long category names.

## 3. Filter the whole custom-range report

In `Statistics/statistics.py`, `show_custom_range_statistics_view()` currently
includes every investment in the summary but none in the transaction list.
Use the same selection for both:

1. Keep the existing `from_date < to_date` validation. With no selection, show
   `no_selected_category` even if the account owns investments. Any one type
   alone is sufficient.
2. Pass all selected IDs to `get_transactions_by_range()` for the inclusive
   date range. Group by category ID. Only income and expense groups feed their
   respective totals, averages, rankings and percentages.
3. Pass **only selected investment IDs** to `InvestmentQuery.get_period_statistics()`.
   It replays earlier history to establish the opening value, counts transfers
   and market changes only inside the range, and returns the closing value.
   Do not calculate the value from range rows alone. A selected fund with no
   activity retains its opening value and shows zero period totals.
4. Reuse `add_investments_statistics()` and `get_net_result_text()`. With no
   investments selected, pass `None`, omit the block and show ordinary net
   income. Otherwise show cash change (income − expenses − deposits + withdrawals)
   and cash + investments change (income − expenses + market change). Keep
   monthly, quarterly and yearly reports account-wide.
5. In the transactions pane, group selected funds under Investments. Within
   each fund, list operations by date then ID with date, translated operation,
   entered amount and optional name. A revaluation amount is an absolute value,
   not income. Reuse the no-transactions row for inactive funds. The two copy
   actions in `Statistics/copy_statistics.py` should copy the displayed lists
   without re-querying or including unselected categories.
6. Treat category and transaction names as literal text in the picker, Search
   and both report panes. For example, `Fund <Core> & Partners` must survive
   both display and copying. Separate copied summary rows and all four fields
   of investment transactions, keeping the three-column cash format unchanged.

**Example:** Select income 300, expenses 100 and Bonds, but not Index fund.
Bonds opens at 100, is revalued to 150 and then pays out 120 on the same day.
Show Bonds at 30, withdrawals 120, market change +50, cash change +320 and
combined change +250. Deselecting Bonds restores net income 200 and removes
both its summary and its operations, regardless of Index fund activity.

## 4. Same-day investment operations

`calculate_investment_timeline()` in `backend/investment_query.py` currently
sorts transfers before revaluations. With an opening value of 100, the following
independent cases reproduce the problem:

| Entries in order on one date | Current result | Required result | Market change |
| --- | --- | --- | --- |
| Revalue to 150, deposit 20 | 150 | 170 | +50 |
| Revalue to 150, withdraw 20 | 150 | 130 | +50 |
| Revalue to 150, withdraw 120 | Rejected | 30 | +50 |
| Deposit 20, revalue to 150 | 150 | 150 | +30 |
| Withdraw 20, revalue to 150 | 150 | 150 | +70 |

* Remove operation-type priority. Sort each category by `(date, transaction.id)`,
  treating a new unsaved ID as infinity for that date. The auto-generated ID
  gives a stable order after saving and reloading. Earlier dates still come
  first even when entered later. An edit retains its ID, including when moved
  to another day; deletion removes just that point.
* Keep revaluations absolute. Market change is the new value minus the value
  immediately before that operation. Deposits add and withdrawals subtract;
  only those transfers affect cash. Preserve two-decimal rounding.
* Keep `validate_category_timeline()` on the same calculation for add, edit
  and delete. Reject any negative intermediate value, even if a later deposit
  or revaluation would cover it. With a value of 150, withdrawing 150 succeeds;
  150.01 fails without saving. Preserve the existing date and amount checks.
* Apply the rule to **all records** without rewriting IDs, dates or amounts.
  Historical values and gains can change where a revaluation was entered first.
  Do not move previous-day workaround entries or silently reorder old withdrawals
  to mask a negative value.
* Verify `AppManagement/transaction.py`, `GUI/category.py` and
  `AppManagement/balance.py` use the same timeline for validation, revaluation
  prefill, per-row values, category totals and balance refresh. Keep
  `calculate_current_balance()` after successful investment changes. Sorting
  the table for display must never change the calculation.

## 5. Implementation and verification

1. **Timeline first (`TestInvestments`).** Replace the transfers-first expectation
   in `test_01_timeline`: IDs `1, 2, 3, 4, 5`, revaluation change `+2244`,
   final value `39500`. Cover the table above, multiple revaluations, a downward
   revaluation followed by an excessive withdrawal, and an edit or deletion
   that would invalidate a later withdrawal. Compare preview, saved and reloaded
   values, cash, and the period totals. Retain the backdated-deposit test.
2. **Picker and Search (`TestSearch`, `TestStatistics`).** Switch to the
   relevant tab before clicking visible buttons. Verify per-type bulk actions,
   mixed selections, reset on account change and investment-only accounts.
   Search must find an investment by default, exclude it after removal, and
   leave both regular sums unchanged.
3. **Report (`TestStatistics`, `TestInvestments`).** Update `test_16_period_statistics`
   to select the investment explicitly. Check empty selection, investments only,
   the mixed example above, both date boundaries, prior history, an inactive
   fund and an excluded fund. Assert both panes and their plain-text copies.
   Check that selecting no investments restores the existing percentages.
4. Use explicit dates and the existing `QTimer` modal test pattern. Run the
   selected suites together, then type-check:

   ```bash
   .venv1/bin/python .github/skills/feature-dev-testing/run_selected_tests.py TestInvestments TestStatistics TestSearch TestBalance
   .venv1/bin/python -m mypy .
   ```
