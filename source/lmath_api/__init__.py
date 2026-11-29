"""
lmath_api — an HTTP API for lmath, as a Flask Blueprint you add to an existing site.

    import sys; sys.path.append("/home/YOU/lmath/source")        # the folder holding lmath/ and lmath_api/
    from lmath_api import api_bp
    app.register_blueprint(api_bp, url_prefix="/cas/api")

See API.md in the repository root for setup on PythonAnywhere and the full request/response format.
"""


def __getattr__(name):                      # keep `python -m lmath_api.worker` free of Flask
    if name == "api_bp":
        from .blueprint import api_bp
        return api_bp
    raise AttributeError(name)
