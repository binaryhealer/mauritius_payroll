# Mauritius Director Payroll

Development checkpoint: 2026-12-04

## Implementation status

Functionally tested on payroll-final-test.local.
Not approved for production activation.

## Implemented functionality

- Director remuneration classification.
- Executive and non-executive director capacity.
- Employment contract and board appointment classification.
- Director's Fees Salary Component.
- Director Fees Only Salary Structure.
- Salary Structure Assignment validation.
- Contractual Basic salary separation.
- Fee-only PAYE calculation.
- Combined salary and director fees PAYE calculation.
- Historical Section A PAYE authorisation.
- Effective-dated revocation.
- Future withholding projections.
- Recognition date and confirmation evidence.
- PAYE and statutory snapshot reconciliation.
- Submitted snapshot protection.
- Historical classification change protection.
- Final Salary Slip submission safeguards.
- Optional company Director's Fees expense account.
- Company account mapping validation.
- Fixture export registration.

## Functional regression results

Fee-only director:
- Gross: MUR 30000
- PAYE: MUR 4500
- Net: MUR 25500

Combined remuneration:
- Basic: MUR 40000
- Director fees: MUR 10000
- Gross: MUR 50000
- PAYE: MUR 7500
- CSG Employee: MUR 600
- NSF Employee: MUR 297
- Net: MUR 41603

Historical authorisation:
- March and April: 20 percent withholding.
- May and June following revocation: 15 percent.
- Total gross: MUR 120000
- Total PAYE: MUR 21000
- Total net: MUR 99000

Dedicated director employee:
- Actual Employee, Salary Structure, Assignment
  and Salary Slip lifecycle successfully tested.
- All temporary test records rolled back.

Permanent automated tests: 147.
Cumulative project console checks: 1750.

These figures demonstrate behaviour under configured
test rules, not independent statutory certification.

## Production activation blockers

1. Verify applicable legislation and MRA guidance for
   the relevant income year.

2. Confirm CSG, NSF, HRDC and PRGF treatment of
   director fees and combined remuneration.

3. Confirm FSC applicability and calculation.

4. Confirm PAYE recognition versus payment date rules.

5. Verify actual accounting recognition and GL postings,
   including prevention of duplicate expense recognition.

6. Resolve effective-dated director classification
   changes and historical payroll transitions.

7. Verify EDF eligibility and mixed remuneration
   scenarios involving EDF.

8. Verify MRA monthly returns, ROE and Statement of
   Emoluments reporting for director remuneration.

9. Complete fresh-install and browser-based UAT.

10. Verify concurrency, opening-history protection,
    unsupported payroll modes and additional payments.

## Activation control

Site configuration:

    mauritius_director_payroll_enabled

Default: 0 (disabled).

Do not enable on a production site until the
production activation blockers have been resolved.

## Accounting configuration

Director's Fees Expense Account is optional for
ordinary payroll setup.

Director payroll requires a valid company expense
ledger and consistent payroll payable mapping.

Do not automatically create accounts in a customer's
Chart of Accounts.

## Historical classification

Direct classification changes are blocked where
submitted payroll or opening history exists.

This is an application safety restriction, not a
statutory prohibition on changing director status.

An effective-dated classification workflow is required
before supporting historical remuneration transitions.
