# access Delta Specification

## ADDED Requirements

### Requirement: Uniform sign-in failure
A failed password sign-in SHALL give the same answer after the same password check work for an unknown email, an account without a password and a wrong password.

#### Scenario: Failed sign-in
- **WHEN** a sign-in fails for one of these reasons
- **THEN** the status, the answer, its headers without the date and the number of hash iterations are the same
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_failed_sign_in_costs_the_same_for_each_reason`

#### Scenario: Locked sign-in
- **WHEN** a sign-in comes after too many failures for a known or an unknown email
- **THEN** the status, the answer and its headers without the date are the same
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_locked_sign_in_is_the_same_for_a_known_and_an_unknown_email`

### Requirement: No open connection during the password check
A password sign-in SHALL close its database connection before it checks the password.

#### Scenario: Password check
- **WHEN** a person signs in with a known or an unknown email
- **THEN** no database connection of the request is open while the hash runs
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_no_database_connection_is_open_during_the_password_check`

### Requirement: Validation errors name fields only
A 422 answer of the API SHALL hold the location, the reason and the error type of each refused field only. A 400 for a brand profile SHALL name the field or the position and SHALL NOT hold a submitted value. A 400 for app settings SHALL NOT hold a secret, a full address, or its user part, path or query; it can name the host, the port or the app. Other rules can quote the value, such as the workspace slug.

#### Scenario: Refused request
- **WHEN** a request has a field with a wrong type, a missing field or text that is not JSON
- **THEN** each error has a location, a message and a type only, and no submitted value
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_validation_error_does_not_repeat_the_body`

#### Scenario: A service refuses the values
- **WHEN** a service refuses the settings or the address of an app, a brand profile, a prohibited phrase or brand YAML
- **THEN** the answer is 400 and its message has the field, or the position in the list or the YAML
- **AND** it holds no submitted value, except the host, the port or the name of an app
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_service_validation_error_names_the_field_only`

### Requirement: Text that cannot be stored
When the API would store or look up a text with a NUL character, it SHALL answer 400 and log the route template without the text, before or after sign-in. Other database errors SHALL stay server errors.

#### Scenario: NUL character
- **WHEN** a sign-in email or a brand profile has a NUL character
- **THEN** the answer is 400 and nothing is saved
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_nul_character_is_refused`, `tests/test_sign_in_hardening.py::test_log_of_a_nul_character_names_the_route_only`, `tests/test_sign_in_hardening.py::test_other_database_errors_stay_errors`

### Requirement: Google sign-in cookie that cannot be read
The API SHALL redirect to the sign-in page with the normal error when the Google sign-in cookie cannot be read.

#### Scenario: Nested value
- **WHEN** the cookie holds a deeply nested value
- **THEN** the API redirects with `login_error=google_failed`
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_google_cookie_that_cannot_be_read`

### Requirement: Security token of any text
The API SHALL answer 403 when the security token of a request does not match, whatever characters it has.

#### Scenario: Token with characters outside ASCII
- **WHEN** the token in the cookie and the token in the header have different characters outside ASCII
- **THEN** the API answers 403
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_csrf_token_that_is_not_ascii_is_refused`

### Requirement: Request size limit
The API and the bundled Caddyfiles SHALL refuse a request body larger than 2 MiB with the status 413.

#### Scenario: Large body
- **WHEN** a route reads a body larger than the limit, with or without a declared length
- **THEN** the API answers 413
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_body_over_the_limit_is_refused`, `tests/test_sign_in_hardening.py::test_caddyfiles_have_the_limit_of_the_api`

#### Scenario: Longest article
- **WHEN** an article of 200,000 characters arrives with JSON escapes
- **THEN** its size is accepted
- **Slice:** S1
- **Tests:** `tests/test_sign_in_hardening.py::test_longest_article_is_under_the_limit`
