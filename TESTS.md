# Test coverage

Run the full Django test suite with:

```bash
python manage.py test
```

## `test_transcript`

- Submits a duplicate transcript request and takes it through approval and fee payment.
- Verifies a rejected deposit slip can be replaced, then verifies payment and approval.
- Marks the application completed and checks each resulting status.

## `test_medical_leave_and_return`

- Confirms medical leave approval is blocked until Health Centre verification is checked.
- Returns the request with remarks, then lets the student resubmit it.
- Verifies the PS health check and Record Officer approval complete the route.

## `test_withdrawal_deadline_and_cancel`

- Submits a course withdrawal and confirms the student can cancel it.
- Sets the application's deadline in the past and attempts another submission.
- Checks that the form displays the last-date validation message.

## `test_every_seeded_workflow_completes`

- Submits each seeded application type with its required fields and attachments.
- Exercises each configured approval step and any fee/slip verification flow.
- Verifies every application reaches `Completed`.

## `test_workflow_test_matrix_is_admin_only_and_persists_marks`

- Confirms admins can open the matrix and see application and flow columns.
- Saves one tested mark and verifies it persists without marking the other flows.
- Confirms a student is denied access to the matrix.

## `test_every_screen_opens`

- Requests the student, staff, and admin pages, plus an application attachment.
- Checks that each authenticated page responds successfully.
- Confirms the login page is available when unauthenticated.
