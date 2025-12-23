"""
Flask OIDC Authentication Library

A generic, reusable OpenID Connect authentication library for Flask applications.
Works with any OIDC-compliant provider.

Basic Usage:
    from flask_oidc import FlaskOIDC
    
    app = Flask(__name__)
    oidc = FlaskOIDC(app, 
                     client_id='your_client_id',
                     client_secret='your_client_secret',
                     oidc_server='https://your-provider.com',
                     base_url='https://your-domain.com/your-app')
    
    # Or use init_app pattern:
    oidc = FlaskOIDC()
    oidc.init_app(app, client_id='...', ...)

Provider Examples:

    # Google
    oidc = FlaskOIDC(
        app,
        client_id='your_google_client_id',
        client_secret='your_google_client_secret',
        oidc_server='https://accounts.google.com',
        scopes=['openid', 'profile', 'email'],
        base_url='https://yourapp.com'
    )

    # Okta
    oidc = FlaskOIDC(
        app,
        client_id='your_okta_client_id',
        client_secret='your_okta_client_secret',
        oidc_server='https://your-domain.okta.com',
        logout_redirect_url='https://your-domain.okta.com/oauth2/v1/logout',
        scopes=['openid', 'profile', 'email', 'groups'],
        base_url='https://yourapp.com'
    )

    # Azure AD
    oidc = FlaskOIDC(
        app,
        client_id='your_azure_client_id',
        client_secret='your_azure_client_secret',
        oidc_server='https://login.microsoftonline.com/your-tenant-id/v2.0',
        scopes=['openid', 'profile', 'email'],
        base_url='https://yourapp.com'
    )
"""

from functools import wraps
from flask import session, redirect, url_for, request, render_template_string
from authlib.integrations.flask_client import OAuth


class FlaskOIDC:
    """
    Generic OIDC authentication handler for Flask applications.
    
    This class provides a simple interface for integrating OpenID Connect
    authentication into Flask applications. It works with any OIDC-compliant
    provider by accepting the provider's configuration as parameters.
    
    The implementation includes:
    - Standard OIDC authorization code flow with PKCE
    - Login, logout, and callback route handlers
    - Authentication decorators (@login_required)
    - Authorization decorators (@group_required, @affiliation_required)
    - Helper methods for accessing user claims
    """
    
    # Default scopes (minimal OIDC standard scopes)
    DEFAULT_SCOPES = [
        'openid',
        'profile',
        'email'
    ]
    
    def __init__(self, app=None, **kwargs):
        """
        Initialize FlaskOIDC.
        
        Args:
            app: Flask application instance (optional, can use init_app later)
            **kwargs: Configuration parameters (see init_app for details)
        """
        self.app = None
        self.oauth = None
        self.oidc_client = None
        self.config = {}
        
        if app is not None:
            self.init_app(app, **kwargs)
    
    def init_app(self, app, 
                 client_id=None,
                 client_secret=None,
                 oidc_server=None,
                 base_url=None,
                 server_metadata_path='/.well-known/openid-configuration',
                 scopes=None,
                 login_route='/login',
                 callback_route='/oauth_callback',
                 logout_route='/logout',
                 logout_redirect_url=None,
                 userinfo_key='oidc_user',
                 url_prefix=''):
        """
        Initialize the Flask application for OIDC authentication.
        
        Args:
            app: Flask application instance
            client_id: OIDC client ID from your provider
            client_secret: OIDC client secret from your provider
            oidc_server: Base URL of OIDC provider (e.g., 'https://auth.example.com')
            base_url: Base URL of your application (e.g., 'https://example.com/myapp')
            server_metadata_path: Path to OIDC discovery document 
                                 (default: '/.well-known/openid-configuration')
            scopes: List of OIDC scopes to request (default: ['openid', 'profile', 'email'])
            login_route: Route for login endpoint (default: '/login')
            callback_route: Route for OAuth callback (default: '/oauth_callback')
            logout_route: Route for logout endpoint (default: '/logout')
            logout_redirect_url: URL to redirect to after logout (default: base_url or '/')
            userinfo_key: Session key for storing user info (default: 'oidc_user')
            url_prefix: URL prefix for the application (e.g., '/myapp')
        """
        self.app = app
        
        # Validate required config
        if not client_id or not client_secret:
            raise ValueError("client_id and client_secret are required")
        if not oidc_server:
            raise ValueError("oidc_server is required (e.g., 'https://auth.example.com')")
        
        # Store configuration
        self.config = {
            'client_id': client_id,
            'client_secret': client_secret,
            'oidc_server': oidc_server.rstrip('/'),
            'base_url': base_url.rstrip('/') if base_url else None,
            'server_metadata_path': server_metadata_path,
            'scopes': scopes or self.DEFAULT_SCOPES,
            'login_route': login_route,
            'callback_route': callback_route,
            'logout_route': logout_route,
            'logout_redirect_url': logout_redirect_url or (base_url.rstrip('/') if base_url else '/'),
            'userinfo_key': userinfo_key,
            'url_prefix': url_prefix.rstrip('/') if url_prefix else ''
        }
        
        # Initialize OAuth
        self.oauth = OAuth(app)
        
        # Build server metadata URL
        server_metadata_url = f"{self.config['oidc_server']}{server_metadata_path}"
        
        # Register OIDC provider
        self.oidc_client = self.oauth.register(
            name='oidc',
            client_id=self.config['client_id'],
            client_secret=self.config['client_secret'],
            server_metadata_url=server_metadata_url,
            client_kwargs={
                'scope': ' '.join(self.config['scopes']),
                'code_challenge_method': 'S256'  # Enable PKCE
            }
        )
        
        # Register routes
        self._register_routes()
    
    def _register_routes(self):
        """Register authentication routes with the Flask app."""
        app = self.app
        url_prefix = self.config['url_prefix']
        
        @app.route(f"{url_prefix}{self.config['login_route']}")
        def oidc_login():
            """Initiate OIDC authentication flow."""
            redirect_uri = self._get_redirect_uri()
            return self.oidc_client.authorize_redirect(redirect_uri)
        
        @app.route(f"{url_prefix}{self.config['callback_route']}")
        def oidc_callback():
            """Handle OAuth callback from OIDC provider."""
            try:
                # Exchange authorization code for tokens
                token = self.oidc_client.authorize_access_token()
                
                # Get user info from the userinfo endpoint
                user_info = self.oidc_client.userinfo(token=token)
                
                # Store user info in session
                session[self.config['userinfo_key']] = dict(user_info)
                
                # Get the next URL from state or default to index
                next_url = session.pop('oidc_next_url', f'{url_prefix}/')
                return redirect(next_url)
                
            except Exception as e:
                # Allow app to handle errors via error handler
                app.logger.error(f"OIDC callback error: {e}")
                raise
        
        @app.route(f"{url_prefix}{self.config['logout_route']}")
        def oidc_logout():
            """Logout user from application and OIDC provider."""
            # Clear session
            session.pop(self.config['userinfo_key'], None)
            
            # Redirect to provider logout or application home
            return redirect(self.config['logout_redirect_url'])
    
    def _get_redirect_uri(self):
        """
        Get the OAuth callback redirect URI.
        
        Returns:
            str: Full callback URL
        """
        if self.config['base_url']:
            # Use configured base URL (for production behind proxy)
            return f"{self.config['base_url']}{self.config['callback_route']}"
        else:
            # Generate from current request (for local development)
            return url_for('oidc_callback', _external=True)
    
    def login_required(self, f):
        """
        Decorator to require OIDC authentication for a route.
        
        Usage:
            @app.route('/protected')
            @oidc.login_required
            def protected_page():
                user = oidc.get_user()
                return f"Hello, {user['name']}"
        
        Args:
            f: The view function to decorate
            
        Returns:
            Decorated function that requires authentication
        """
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not self.is_authenticated():
                # Store the URL they were trying to access
                session['oidc_next_url'] = request.url
                return redirect(url_for('oidc_login'))
            return f(*args, **kwargs)
        return decorated_function
    
    def is_authenticated(self):
        """
        Check if the current user is authenticated.
        
        Returns:
            bool: True if user is authenticated, False otherwise
        """
        return self.config['userinfo_key'] in session
    
    def get_user(self):
        """
        Get the authenticated user's information.
        
        Returns:
            dict: User information from OIDC provider, or None if not authenticated
        """
        return session.get(self.config['userinfo_key'])
    
    def get_user_attribute(self, attribute, default=None):
        """
        Get a specific attribute from the authenticated user's information.
        
        Args:
            attribute: The attribute name (e.g., 'sub', 'email', 'name')
            default: Default value if attribute not found
            
        Returns:
            The attribute value or default
        """
        user = self.get_user()
        if user:
            return user.get(attribute, default)
        return default
    
    def has_group(self, group_name):
        """
        Check if the authenticated user is a member of a specific group.
        
        Note: This assumes your OIDC provider includes a 'groups' claim.
        Many enterprise providers (Okta, Azure AD, etc.) include this claim
        when the appropriate scope is requested.
        
        Args:
            group_name: The group name to check
            
        Returns:
            bool: True if user is in the group, False otherwise
        """
        user = self.get_user()
        if user and 'groups' in user:
            groups = user['groups']
            # Handle both string and list formats
            if isinstance(groups, str):
                return group_name in groups.split(',')
            elif isinstance(groups, list):
                return group_name in groups
        return False
    
    def has_affiliation(self, affiliation):
        """
        Check if the authenticated user has a specific affiliation.
        
        Note: This assumes your OIDC provider includes an 'affiliations' claim.
        This is common in academic institutions and enterprise providers but 
        may not be available from all providers. Check your provider's claims 
        documentation.
        
        Args:
            affiliation: The affiliation to check (e.g., 'STUDENT', 'EMPLOYEE')
            
        Returns:
            bool: True if user has the affiliation, False otherwise
        """
        user = self.get_user()
        if user and 'affiliations' in user:
            affiliations = user['affiliations']
            # Handle both string and list formats
            if isinstance(affiliations, str):
                return affiliation.upper() in affiliations.upper()
            elif isinstance(affiliations, list):
                return affiliation.upper() in [a.upper() for a in affiliations]
        return False
    
    def group_required(self, *group_names):
        """
        Decorator to require membership in one or more groups.
        
        Usage:
            @app.route('/admin')
            @oidc.login_required
            @oidc.group_required('admin_group', 'superuser_group')
            def admin_page():
                return "Admin area"
        
        Args:
            *group_names: One or more group names (user must be in at least one)
            
        Returns:
            Decorator function
        """
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                if not self.is_authenticated():
                    return "Unauthorized", 403
                
                # Check if user is in any of the required groups
                for group in group_names:
                    if self.has_group(group):
                        return f(*args, **kwargs)
                
                return "Forbidden - insufficient permissions", 403
            return decorated_function
        return decorator
    
    def affiliation_required(self, *affiliations):
        """
        Decorator to require specific affiliation(s).
        
        Usage:
            @app.route('/student-only')
            @oidc.login_required
            @oidc.affiliation_required('STUDENT')
            def student_page():
                return "Student area"
        
        Args:
            *affiliations: One or more affiliations (user must have at least one)
            
        Returns:
            Decorator function
        """
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                if not self.is_authenticated():
                    return "Unauthorized", 403
                
                # Check if user has any of the required affiliations
                for affiliation in affiliations:
                    if self.has_affiliation(affiliation):
                        return f(*args, **kwargs)
                
                return "Forbidden - insufficient permissions", 403
            return decorated_function
        return decorator
