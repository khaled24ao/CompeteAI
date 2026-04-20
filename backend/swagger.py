"""OpenAPI/Swagger documentation for CompeteAI."""
from flasgger import Swagger
from flask import Blueprint, jsonify

swagger_template = {
    "info": {
        "title": "CompeteAI API",
        "version": "2.0.0",
        "description": """
## CompeteAI - Competitive Intelligence Platform

### Features
- **Competitor Analysis**: AI-powered competitive research
- **Real-time Monitoring**: WebSocket updates on analysis progress
- **Multi-tenant**: Organization-based collaboration
- **Export**: PDF, JSON, CSV, Markdown formats
- **Scheduled Reports**: Automated daily/weekly digests

### Authentication
API uses Bearer JWT tokens. Include in Authorization header:
```
Authorization: Bearer <your_access_token>
```

### Rate Limits
- Free tier: 100 requests/hour
- Starter: 500 requests/hour
- Pro: 2000 requests/hour
- Enterprise: Unlimited
        """
    },
    "securityDefinitions": {
        "Bearer": {
            "type": "apiKey",
            "name": "Authorization",
            "in": "header",
            "description": "JWT Authorization header using the Bearer scheme. Example: \"Bearer {token}\""
        }
    },
    "security": [{"Bearer": []}]
}

swagger = Swagger(template=swagger_template)


def register_swagger(app):
    """Register Swagger documentation with Flask app."""
    swagger.init_app(app)


# API documentation blueprint (alternative to flasgger)
api_docs_bp = Blueprint('api_docs', __name__)

@api_docs_bp.route('/docs')
def api_docs():
    """Render API documentation page."""
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>CompeteAI API Documentation</title>
        <link href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css" rel="stylesheet">
    </head>
    <body>
        <div id="swagger-ui"></div>
        <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
        <script>
            const ui = SwaggerUIBundle({
                url: '/api/v2/openapi.json',
                dom_id: '#swagger-ui',
            });
        </script>
    </body>
    </html>
    '''

@api_docs_bp.route('/api/v2/openapi.json')
def openapi_spec():
    """Generate OpenAPI 3.0 specification."""
    spec = {
        "openapi": "3.0.0",
        "info": {
            "title": "CompeteAI API v2",
            "version": "2.0.0",
            "description": "Competitive Intelligence Platform API"
        },
        "servers": [
            {"url": "http://localhost:5000", "description": "Development"},
            {"url": "https://api.competeai.com", "description": "Production"}
        ],
        "paths": {
            "/auth/register": {
                "post": {
                    "summary": "Register new user",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["email", "password"],
                                    "properties": {
                                        "email": {"type": "string", "format": "email"},
                                        "password": {"type": "string", "minLength": 8},
                                        "first_name": {"type": "string"},
                                        "last_name": {"type": "string"},
                                        "organization_name": {"type": "string"}
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "201": {"description": "User created successfully"},
                        "400": {"description": "Validation error"}
                    }
                }
            },
            "/auth/login": {
                "post": {
                    "summary": "User login",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["email", "password"],
                                    "properties": {
                                        "email": {"type": "string", "format": "email"},
                                        "password": {"type": "string"}
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {"description": "Login successful"},
                        "401": {"description": "Invalid credentials"}
                    }
                }
            },
            "/api/v1/analyze": {
                "post": {
                    "summary": "Create competitor analysis",
                    "security": [{"Bearer": []}],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["company"],
                                    "properties": {
                                        "company": {"type": "string", "description": "Company to analyze"},
                                        "competitors": {
                                            "type": "array",
                                            "items": {"type": "string"}
                                        },
                                        "industry": {"type": "string"},
                                        "location": {"type": "string"}
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "202": {
                            "description": "Analysis queued",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "analysis_id": {"type": "string", "format": "uuid"},
                                            "task_id": {"type": "string"},
                                            "status": {"type": "string", "enum": ["queued", "processing"]}
                                        }
                                    }
                                }
                            }
                        },
                        "429": {"description": "Rate limit exceeded"}
                    }
                }
            },
            "/api/v1/analyses/{analysis_id}": {
                "get": {
                    "summary": "Get analysis by ID",
                    "parameters": [
                        {
                            "name": "analysis_id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string", "format": "uuid"}
                        }
                    ],
                    "responses": {
                        "200": {"description": "Analysis found"},
                        "404": {"description": "Analysis not found"}
                    }
                }
            },
            "/api/v1/export/analysis/{analysis_id}": {
                "get": {
                    "summary": "Export analysis in various formats",
                    "parameters": [
                        {
                            "name": "analysis_id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string", "format": "uuid"}
                        },
                        {
                            "name": "format",
                            "in": "query",
                            "required": False,
                            "schema": {
                                "type": "string",
                                "enum": ["pdf", "json", "csv", "md"],
                                "default": "json"
                            }
                        }
                    ],
                    "responses": {
                        "200": {"description": "Export successful"},
                        "404": {"description": "Analysis not found"}
                    }
                }
            },
            "/api/v1/organizations": {
                "post": {
                    "summary": "Create organization",
                    "security": [{"Bearer": []}],
                    "responses": {
                        "201": {"description": "Organization created"}
                    }
                }
            },
            "/api/v1/search": {
                "get": {
                    "summary": "Search the web",
                    "parameters": [
                        {
                            "name": "q",
                            "in": "query",
                            "required": True,
                            "schema": {"type": "string"}
                        },
                        {
                            "name": "source",
                            "in": "query",
                            "schema": {
                                "type": "string",
                                "enum": ["duckduckgo", "newsapi", "reddit", "trustpilot"],
                                "default": "duckduckgo"
                            }
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 10}
                        }
                    ],
                    "responses": {
                        "200": {"description": "Search results"}
                    }
                }
            }
        },
        "components": {
            "schemas": {
                "Analysis": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "format": "uuid"},
                        "company": {"type": "string"},
                        "status": {"type": "string", "enum": ["pending", "processing", "completed", "failed"]},
                        "created_at": {"type": "string", "format": "date-time"}
                    }
                },
                "Error": {
                    "type": "object",
                    "properties": {
                        "error": {"type": "string"},
                        "message": {"type": "string"}
                    }
                }
            }
        }
    }
    return jsonify(spec)
