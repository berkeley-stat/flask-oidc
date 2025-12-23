# Flask OIDC

A generic, reusable OpenID Connect (OIDC) authentication library for Flask applications, built on [Authlib](https://authlib.org/).

## Features

- Works with any OIDC-compliant provider (Google, Okta, Azure AD, Auth0, etc.)
- Implements standard OAuth 2.0 Authorization Code Flow with PKCE
- Simple decorator-based authentication (`@login_required`)
- Group and affiliation-based authorization decorators
- Session management
- Configurable for providers with non-standard endpoints
- Type-safe and well-documented

## Installation

Install directly from GitHub:

```bash
pip install git+https://github.com/berkeley-stat/flask-oidc.git
```

Or add to your `requirements.txt`:

```
git+https://github.com/berkeley-stat/flask-oidc.git
```

## Quick Start

```python
from flask import Flask
from flask_oidc import FlaskOIDC

app = Flask(__name__)
app.secret_key = 'your-secret-key'

# Initialize OIDC
oidc = FlaskOIDC(
    app,
    client_id='your_client_id',
    client_secret='your_client_secret',
    oidc_server='https://auth.example.com',
    base_url='https://app.example.com'
)

@app.route('/')
@oidc.login_required
def index():
    user = oidc.get_user()
    return f"Hello, {user['name']}!"

if __name__ == '__main__':
    app.run()
```

## Provider Examples

### Google

```python
oidc = FlaskOIDC(
    app,
    client_id='your_google_client_id.apps.googleusercontent.com',
    client_secret='your_google_client_secret',
    oidc_server='https://accounts.google.com',
    base_url='https://app.example.com',
    scopes=['openid', 'profile', 'email']
)
```

### Okta

```python
oidc = FlaskOIDC(
    app,
    client_id='your_okta_client_id',
    client_secret='your_okta_client_secret',
    oidc_server='https://dev-12345.okta.com',
    logout_redirect_url='https://dev-12345.okta.com/oauth2/v1/logout',
    base_url='https://app.example.com',
    scopes=['openid', 'profile', 'email', 'groups']
)
```

### Azure AD

```python
oidc = FlaskOIDC(
    app,
    client_id='your_azure_client_id',
    client_secret='your_azure_client_secret',
    oidc_server='https://login.microsoftonline.com/12345678-1234-1234-1234-123456789abc/v2.0',
    base_url='https://app.example.com',
    scopes=['openid', 'profile', 'email']
)
```

### Custom Provider (Non-standard endpoints)

```python
oidc = FlaskOIDC(
    app,
    client_id='your_client_id',
    client_secret='your_client_secret',
    oidc_server='https://auth.example.org',
    server_metadata_path='/custom/path/.well-known/openid-configuration',
    logout_redirect_url='https://auth.example.org/logout',
    base_url='https://app.example.com',
    scopes=['openid', 'profile', 'email', 'custom_scope']
)
```

## Configuration Parameters

### Required Parameters

- `client_id` - OIDC client ID from your provider
- `client_secret` - OIDC client secret from your provider
- `oidc_server` - Base URL of your OIDC provider (e.g., `https://accounts.google.com`)

### Optional Parameters

- `base_url` - Base URL of your application (required when behind a proxy)
- `server_metadata_path` - Path to OIDC discovery document (default: `/.well-known/openid-configuration`)
- `scopes` - List of scopes to request (default: `['openid', 'profile', 'email']`)
- `login_route` - Login endpoint route (default: `/login`)
- `callback_route` - OAuth callback route (default: `/oauth_callback`)
- `logout_route` - Logout endpoint route (default: `/logout`)
- `logout_redirect_url` - Where to redirect after logout (default: `base_url` or `/`)
- `userinfo_key` - Session key for user info (default: `oidc_user`)
- `url_prefix` - URL prefix for your app (default: `''`)

## Usage

### Basic Authentication

```python
@app.route('/protected')
@oidc.login_required
def protected_page():
    user = oidc.get_user()
    return f"Hello, {user['name']}!"
```

### Check Authentication Status

```python
@app.route('/')
def home():
    if oidc.is_authenticated():
        return "You are logged in!"
    else:
        return "Please log in."
```

### Access User Information

```python
@app.route('/profile')
@oidc.login_required
def profile():
    user = oidc.get_user()
    # Access standard OIDC claims
    email = user.get('email')
    name = user.get('name')
    sub = user.get('sub')  # Unique user identifier
    
    # Or use the helper method
    email = oidc.get_user_attribute('email')
    
    return render_template('profile.html', user=user)
```

### Group-Based Authorization

Many enterprise OIDC providers (Okta, Azure AD, etc.) include a `groups` claim when the appropriate scope is requested.

```python
@app.route('/admin')
@oidc.login_required
@oidc.group_required('admin', 'superuser')  # User must be in at least one group
def admin_page():
    return "Admin area"

# Or check programmatically
@app.route('/dashboard')
@oidc.login_required
def dashboard():
    if oidc.has_group('admin'):
        return "Admin dashboard"
    else:
        return "User dashboard"
```

### Affiliation-Based Authorization

Some providers (especially academic institutions) include custom affiliation claims:

```python
@app.route('/students')
@oidc.login_required
@oidc.affiliation_required('STUDENT', 'AFFILIATE')
def student_page():
    return "Student area"

# Or check programmatically
if oidc.has_affiliation('EMPLOYEE'):
    # Do something
```

### Custom Routes

By default, the library registers these routes:
- `/login` - Initiates OIDC login
- `/oauth_callback` - OAuth callback (must be registered with your OIDC provider)
- `/logout` - Logs out and redirects to provider logout

You can customize these:

```python
oidc = FlaskOIDC(
    app,
    # ... other config ...
    login_route='/auth/login',
    callback_route='/auth/callback',
    logout_route='/auth/logout'
)
```

### Application with URL Prefix

If your app is deployed at a subpath (e.g., `https://example.com/myapp`):

```python
oidc = FlaskOIDC(
    app,
    # ... other config ...
    base_url='https://example.com/myapp',
    url_prefix='/myapp'
)

@app.route('/myapp/')
def index():
    return "Home page"
```

## Behind a Proxy

When running behind nginx or another reverse proxy:

```python
from werkzeug.middleware.proxy_fix import ProxyFix

app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

oidc = FlaskOIDC(
    app,
    # ... other config ...
    base_url='https://example.com/myapp'  # Important: use the public URL
)
```

## Provider Setup

### Registering Your Application

You need to register your application with your OIDC provider and obtain:
1. Client ID
2. Client Secret
3. Allowed redirect URIs (must include your callback URL)

**Example redirect URI:** `https://app.example.com/oauth_callback`

Make sure to register:
- Production: `https://app.example.com/oauth_callback`
- Development: `http://localhost:5000/oauth_callback`

### Required Scopes

At minimum, you need:
- `openid` - Required for OIDC
- `profile` - For basic profile information
- `email` - For email address

Additional scopes depend on your provider and what claims you need.

## Security Considerations

1. **Always use HTTPS in production** - OAuth 2.0 requires secure connections
2. **Keep secrets secure** - Never commit client secrets to version control
3. **Use environment variables** - Store configuration in environment variables
4. **Set a strong secret key** - Flask's `app.secret_key` must be random and secure
5. **Validate redirect URIs** - Ensure your provider only allows expected redirect URIs

## Development

### Local Development

For local development, you may need to:
1. Register `http://localhost:5000/oauth_callback` with your provider
2. Not specify `base_url` (the library will auto-detect from the request)

```python
oidc = FlaskOIDC(
    app,
    client_id='dev_client_id',
    client_secret='dev_client_secret',
    oidc_server='https://auth.example.com',
    # Don't set base_url for local dev
)
```

### Testing

The library uses standard Flask testing patterns:

```python
def test_login_required():
    with app.test_client() as client:
        # Without authentication
        rv = client.get('/protected')
        assert rv.status_code == 302  # Redirect to login
        
        # With authentication (mock the session)
        with client.session_transaction() as sess:
            sess['oidc_user'] = {'sub': '123', 'name': 'Test User'}
        
        rv = client.get('/protected')
        assert rv.status_code == 200
```

## Built With

This library is a Flask-specific wrapper around [Authlib](https://authlib.org/). Authlib handles the OAuth 2.0 and OIDC protocol implementation, while Flask OIDC provides:
- Provider-agnostic configuration
- Flask decorator patterns
- Helper methods for common authorization patterns
- Support for non-standard OIDC providers

If you need lower-level control or want to use OIDC with a different Python framework, check out Authlib directly.

## License

BSD 3-Clause License. See LICENSE file for details.

## Contributing

Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

### Development Setup

Install pre-commit hooks to automatically check code quality:

```bash
pip install pre-commit
pre-commit install
```

The project uses [Ruff](https://github.com/astral-sh/ruff) for linting and formatting. Pre-commit will automatically run these checks before each commit.

You can also run checks manually:

```bash
# Run linter
ruff check .

# Run linter with auto-fix
ruff check --fix .

# Run formatter
ruff format .
```
