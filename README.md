# NoCall Python SDK

Official Python client for the [NoCall API](https://nocall.io): phone number lookup, who is calling, spam call and SMS scam checks, for phone numbers from every country.

> **Status: beta.** Install it from this repository; it is not in a package registry yet.

## Install

Python 3.10 or newer. No dependencies.

```bash
pip install git+https://github.com/NoCall-App/nocall-python
```

## Use

Create an API key in [your NoCall account](https://nocall.io/en/account#api) and set it as `NOCALL_API_KEY` on your server. Never put it in an app, a web page or a repository.

```python
from nocall import NoCall

nocall = NoCall()  # reads NOCALL_API_KEY

answer = nocall.who_calls("+12025550123", "US")
print(answer.result["risk"], answer.result["reportCount"], answer.meta)
```

Every tool of the API works the same way: pass its name and its input.

```python
nocall.call("sms-check", {"message": "Your parcel is held. Pay at https://example.invalid", "language": "en", "country": "GB"})
nocall.call("link-check", {"url": "https://example.com/login", "country": "US"})
nocall.bulk("phone-risk", [{"phone": "+12025550123"}, {"phone": "+34600111222"}])
nocall.account()  # credits left, free
```

The [API reference](https://github.com/NoCall-App/nocall-docs/blob/main/docs/api/api.md) lists all the tools, their input and their result. Missing data does not prove that a number is safe.

## Errors

```python
from nocall import NoCallError

try:
    nocall.who_calls("123")
except NoCallError as error:
    print(error.status, error.code, error, error.request_id)
```

## Credits and retries

A lookup costs 1 credit. Invalid input and errors are free.

Network problems, server errors and short waits asked by the API are retried, 2 times at most. Each lookup carries one idempotency key and every retry reuses it, so it is not charged twice. An exhausted quota is never retried.

Change the timeout, the retries or the address with `NoCall(api_key, base_url=..., timeout=..., max_retries=...)`.

## Links

- Guides and API reference: [NoCall-App/nocall-docs](https://github.com/NoCall-App/nocall-docs)
- OpenAPI: [api.nocall.io/v2/openapi.json](https://api.nocall.io/v2/openapi.json)
- Support: [support@nocall.io](mailto:support@nocall.io)

## License

[MIT](LICENSE) © Byteguard Sociedad Limitada
