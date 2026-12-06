# Contact Book API

A JSON REST API for managing contacts. Every error comes back as JSON with a sensible status code, input is validated field by field, and all SQL is parameterised.

## Screenshots

![Calling the API with curl](screenshots/api.png)

_Screenshots are real captures of the running project._

## Features

- CRUD: `POST/GET/PATCH/DELETE /contacts`
- Search with `?q=`, filter with `?tag=`, paginate with `?page=` and `?per_page=`
- Field-level validation errors (422), duplicate email (409), bad JSON (400), too large (413)
- Wildcards in search are escaped, SQL injection attempts return nothing
- Request body size limit, `GET /health` endpoint

## Requirements

Python 3.9+

## Run

```bash
pip install -r requirements.txt
python run.py
```

The API listens on http://127.0.0.1:5000. Example:

```bash
curl -X POST localhost:5000/contacts -H 'Content-Type: application/json' \
  -d '{"name":"Ada Lovelace","email":"ada@example.com","tags":["math"]}'
curl 'localhost:5000/contacts?q=ada'
```

## Tests

```bash
python tests/test_api.py
```

9 tests covering CRUD, validation, conflicts, search, pagination, injection attempts and error format.

## Project structure

```
app/__init__.py   # app factory, validation, routes, error handlers
run.py
tests/test_api.py
```

## License

MIT
