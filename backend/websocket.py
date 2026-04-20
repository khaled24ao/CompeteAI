"""WebSocket support for real-time analysis progress."""
import logging
import json
import os
from typing import Dict, Any, Optional
from datetime import datetime
from flask import request, current_app
from flask_socketio import SocketIO, emit, join_room, leave_room, disconnect

logger = logging.getLogger(__name__)

# SocketIO instance (will be initialized in app.py)
socketio: Optional[SocketIO] = None


def init_socketio(app):
    """Initialize SocketIO with Flask app."""
    global socketio
    cors_origins = app.config.get("CORS_ALLOWED_ORIGINS", "*")
    redis_url = app.config.get("REDIS_URL", "redis://localhost:6379/0")
    
    # Determine async_mode based on available dependencies
    try:
        import gevent
        async_mode = 'gevent'
    except ImportError:
        async_mode = 'threading'
    
    socketio = SocketIO(
        app,
        cors_allowed_origins=cors_origins,
        async_mode=async_mode,
        logger=False,
        engineio_logger=False,
        message_queue=redis_url if redis_url and redis_url != "memory://" else None,
        channel="socketio",
    )
    logger.info(f"SocketIO initialized (async={async_mode})")
    return socketio


# ---- Room-based namespaces ----

class AnalysisNamespace:
    """WebSocket namespace for analysis progress."""

    def __init__(self, namespace: str = "/analysis"):
        self.namespace = namespace
    
    def _get_socketio(self):
        """Get appropriate SocketIO instance for current context.
        
        In web process: returns the global socketio attached to Flask app.
        In worker/external process: returns a client connected to message queue.
        """
        global socketio
        if socketio is not None:
            return socketio
        
        # External process (Celery worker) - create standalone client
        from flask_socketio import SocketIO
        import os
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        return SocketIO(message_queue=redis_url)

    def on_connect(self):
        """Handle client connection."""
        logger.info(f"Client connected: {request.sid}")
        emit('connected', {'status': 'connected', 'sid': request.sid})

    def on_disconnect(self):
        """Handle client disconnection."""
        logger.info(f"Client disconnected: {request.sid}")

    def on_join(self, data: Dict[str, Any]):
        """Join analysis room to receive updates.

        Args:
            data: {"analysis_id": "uuid"}
        """
        analysis_id = data.get('analysis_id')
        if analysis_id:
            room = f"analysis_{analysis_id}"
            join_room(room)
            emit('joined', {'room': room, 'analysis_id': analysis_id})
            logger.debug(f"Client {request.sid} joined room {room}")

    def on_leave(self, data: Dict[str, Any]):
        """Leave analysis room."""
        analysis_id = data.get('analysis_id')
        if analysis_id:
            room = f"analysis_{analysis_id}"
            leave_room(room)

    def emit_progress(
        self,
        analysis_id: str,
        step: int,
        total_steps: int,
        message: str,
        data: Optional[Dict] = None,
    ):
        """Emit progress update to analysis room.

        Args:
            analysis_id: Analysis UUID
            step: Current step (1-4)
            total_steps: Total steps (usually 4)
            message: Human-readable message
            data: Optional additional data
        """
        room = f"analysis_{analysis_id}"
        payload = {
            'type': 'progress',
            'step': step,
            'total_steps': total_steps,
            'message': message,
            'progress': round((step / total_steps) * 100, 1),
            'timestamp': datetime.utcnow().isoformat(),
        }
        if data:
            payload.update(data)

        sio = self._get_socketio()
        sio.emit('analysis_update', payload, room=room, namespace=self.namespace)
        logger.info(f"Progress update: {step}/{total_steps} for {analysis_id} - {message}")
    
    def emit_step(
        self,
        analysis_id: str,
        step_name: str,
        message: str,
        details: Optional[Dict] = None
    ):
        """Emit step-based progress update (legacy compatibility).
        
        Args:
            analysis_id: Analysis UUID
            step_name: Name of current step (e.g., 'search', 'ai_analysis')
            message: Status message
            details: Additional details
        """
        room = f"analysis_{analysis_id}"
        steps = ['search', 'processing', 'analysis', 'complete']
        current_step = steps.index(step_name) + 1 if step_name in steps else 1
        
        payload = {
            'type': 'progress',
            'step': current_step,
            'total_steps': len(steps),
            'message': message,
            'progress': round((current_step / len(steps)) * 100, 1),
            'timestamp': datetime.utcnow().isoformat(),
        }
        if details:
            payload.update(details)
        
        sio = self._get_socketio()
        sio.emit('analysis_update', payload, room=room, namespace=self.namespace)
        logger.info(f"Step: {step_name} (step {current_step}/{len(steps)}) for {analysis_id}")

    def emit_complete(self, analysis_id: str, result: Dict[str, Any]):
        """Emit analysis completion."""
        room = f"analysis_{analysis_id}"
        payload = {
            'type': 'complete',
            'analysis_id': analysis_id,
            'result': result,
            'timestamp': datetime.utcnow().isoformat(),
        }
        sio = self._get_socketio()
        sio.emit('analysis_update', payload, room=room, namespace=self.namespace)
        logger.info(f"Analysis {analysis_id} completed, emitted via WebSocket")

    def emit_error(self, analysis_id: str, error: str, details: Optional[str] = None):
        """Emit error event."""
        room = f"analysis_{analysis_id}"
        payload = {
            'type': 'error',
            'error': error,
            'details': details,
            'timestamp': datetime.utcnow().isoformat(),
        }
        sio = self._get_socketio()
        sio.emit('analysis_update', payload, room=room, namespace=self.namespace)
        logger.warning(f"Error emitted for {analysis_id}: {error}")


# Global namespace instance
analysis_ns = AnalysisNamespace()


# ---- SocketIO event handlers ----

def register_socket_events(socketio_instance: SocketIO):
    """Register all SocketIO event handlers.

    Args:
        socketio_instance: Flask-SocketIO instance
    """
    @socketio_instance.on('connect', namespace='/analysis')
    def on_connect():
        analysis_ns.on_connect()

    @socketio_instance.on('disconnect', namespace='/analysis')
    def on_disconnect():
        analysis_ns.on_disconnect()

    @socketio_instance.on('join', namespace='/analysis')
    def on_join(data):
        analysis_ns.on_join(data)

    @socketio_instance.on('leave', namespace='/analysis')
    def on_leave(data):
        analysis_ns.on_leave(data)

    logger.info("SocketIO events registered on /analysis namespace")
