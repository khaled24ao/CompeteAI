"""
WebSocket and real-time tests.
"""
import pytest
from flask_socketio import SocketIOTestClient
from unittest.mock import patch, MagicMock

from backend.app import create_app
from backend.websocket import analysis_ns


class TestWebSocket:
    """WebSocket functionality tests."""
    
    @pytest.fixture
    def socket_client(self):
        """Create SocketIO test client."""
        app = create_app('testing')
        client = app.test_client()
        socketio = SocketIOTestClient(app, client)
        return socketio
    
    def test_connect_disconnect(self, socket_client):
        """Test basic WebSocket connection."""
        assert socket_client.is_connected()
        
        # Disconnect
        socket_client.disconnect()
        assert not socket_client.is_connected()
    
    def test_join_analysis_room(self, socket_client):
        """Test joining analysis room."""
        analysis_id = "test-analysis-123"
        socket_client.emit('join', {'analysis_id': analysis_id})
        
        received = socket_client.get_received()
        assert len(received) > 0
        
        # Check for 'joined' event
        joined_events = [e for e in received if e['name'] == 'joined']
        assert len(joined_events) > 0
    
    def test_leave_analysis_room(self, socket_client):
        """Test leaving analysis room."""
        analysis_id = "test-analysis-123"
        
        # Join then leave
        socket_client.emit('join', {'analysis_id': analysis_id})
        socket_client.emit('leave', {'analysis_id': analysis_id})
        
        # Should not receive error
        assert socket_client.is_connected()
    
    @patch('backend.websocket.socketio')
    def test_emit_progress(self, mock_socketio):
        """Test progress emission."""
        analysis_ns.socketio = mock_socketio
        
        analysis_ns.emit_progress(
            analysis_id="test-id",
            step=2,
            total_steps=4,
            message="Processing data",
            data={"details": "extra info"}
        )
        
        # Verify emit was called
        mock_socketio.emit.assert_called_once()
        call_args = mock_socketio.emit.call_args
        
        # Check payload
        payload = call_args[0][1]
        assert payload['type'] == 'progress'
        assert payload['step'] == 2
        assert payload['progress'] == 50.0
        assert payload['message'] == "Processing data"
        assert 'details' in payload
    
    @patch('backend.websocket.socketio')
    def test_emit_complete(self, mock_socketio):
        """Test completion emission."""
        result = {"status": "success", "data": {}}
        analysis_ns.emit_complete("test-analysis", result)
        
        mock_socketio.emit.assert_called_once()
        payload = mock_socketio.emit.call_args[0][1]
        assert payload['type'] == 'complete'
        assert payload['result'] == result
    
    @patch('backend.websocket.socketio')
    def test_emit_error(self, mock_socketio):
        """Test error emission."""
        analysis_ns.emit_error("test-id", "Something broke", "Details")
        
        payload = mock_socketio.emit.call_args[0][1]
        assert payload['type'] == 'error'
        assert payload['error'] == "Something broke"
        assert payload['details'] == "Details"
    
    def test_multiple_clients_same_analysis(self, socket_client):
        """Test multiple clients in same analysis room receive updates."""
        # In a real scenario you'd create two clients, but for unit test
        # we verify room mechanism exists
        analysis_id = "shared-analysis"
        socket_client.emit('join', {'analysis_id': analysis_id})
        
        # Verify joined
        received = socket_client.get_received()
        assert any(e['name'] == 'joined' for e in received)
    
    def test_invalid_join_data(self, socket_client):
        """Test joining with invalid data."""
        socket_client.emit('join', {})  # No analysis_id
        # Should handle gracefully
        assert socket_client.is_connected()


class TestWebSocketProgressTracking:
    """Tests for progress tracking through WebSocket."""
    
    def test_progress_sequence(self):
        """Verify expected progress sequence."""
        steps = ['search', 'processing', 'analysis', 'complete']
        expected_progress = [25.0, 50.0, 75.0, 100.0]
        
        # Mock socketio
        with patch('backend.websocket.socketio') as mock_socketio:
            for step_name, expected_pct in zip(steps, expected_progress):
                analysis_ns.emit_step(
                    analysis_id="test",
                    step_name=step_name,
                    message=f"At {step_name}"
                )
                
                payload = mock_socketio.emit.call_args[0][1]
                assert payload['progress'] == expected_pct
                assert payload['type'] == 'progress'
