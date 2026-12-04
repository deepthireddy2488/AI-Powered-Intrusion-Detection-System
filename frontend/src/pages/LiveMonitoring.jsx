
import { useCallback, useEffect, useState } from "react";
import api from "../services/api";
import generateLiveReport from "../utils/generateLiveReport";

function LiveMonitoring() {
    const [isMonitoring, setIsMonitoring] = useState(false);
    const [sessionId, setSessionId] = useState("");
    const [logs, setLogs] = useState([]);
    const [loading, setLoading] = useState(false);
    const [initialLoading, setInitialLoading] = useState(true);
    const [message, setMessage] = useState("");
    const [error, setError] = useState("");

    const fetchCurrentSessionLogs = useCallback(async (id) => {
        if (!id) {
            setLogs([]);
            return;
        }

        try {
            const response = await api.get(
                `/attack-logs/?session_id=${encodeURIComponent(id)}`
            );

            setLogs(Array.isArray(response.data) ? response.data : []);
        } catch (err) {
            console.error("Error fetching live logs:", err);
        }
    }, []);

    const loadMonitoringStatus = useCallback(async () => {
        try {
            const response = await api.get("/live-capture/status");
            const data = response.data;

            if (data.status === "running" && data.session_id) {
                setIsMonitoring(true);
                setSessionId(data.session_id);

                sessionStorage.setItem(
                    "liveMonitoringSessionId",
                    data.session_id
                );

                sessionStorage.setItem(
                    "currentAnalysisSessionId",
                    data.session_id
                );

                await fetchCurrentSessionLogs(data.session_id);
            } else {
                setIsMonitoring(false);
                setSessionId("");
                setLogs([]);

                sessionStorage.removeItem("liveMonitoringSessionId");
                sessionStorage.removeItem("currentAnalysisSessionId");
            }
        } catch (err) {
            console.error("Error loading monitoring status:", err);
            setError("Could not connect to the monitoring service.");
        }
    }, [fetchCurrentSessionLogs]);

    useEffect(() => {
        const initialize = async () => {
            setInitialLoading(true);
            await loadMonitoringStatus();
            setInitialLoading(false);
        };

        initialize();
    }, [loadMonitoringStatus]);

    useEffect(() => {
        if (!isMonitoring || !sessionId) {
            return;
        }

        const interval = setInterval(() => {
            fetchCurrentSessionLogs(sessionId);
        }, 3000);

        return () => clearInterval(interval);
    }, [isMonitoring, sessionId, fetchCurrentSessionLogs]);

    const startMonitoring = async () => {
        setLoading(true);
        setError("");
        setMessage("");

        try {
            const response = await api.post("/live-capture/start");
            const newSessionId = response.data.session_id;

            if (!newSessionId) {
                throw new Error("Backend did not return a session ID.");
            }

            setSessionId(newSessionId);
            setIsMonitoring(true);
            setLogs([]);

            sessionStorage.setItem(
                "liveMonitoringSessionId",
                newSessionId
            );

            sessionStorage.setItem(
                "currentAnalysisSessionId",
                newSessionId
            );

            setMessage(
                "Monitoring session created. Start the Windows local agent using the session ID shown below."
            );
        } catch (err) {
            console.error("Start monitoring error:", err);

            setError(
                err.response?.data?.detail ||
                err.message ||
                "Failed to start monitoring."
            );
        } finally {
            setLoading(false);
        }
    };

    const stopMonitoring = async () => {
        setLoading(true);
        setError("");
        setMessage("");

        try {
            await api.post("/live-capture/stop");

            setIsMonitoring(false);
            setSessionId("");
            setLogs([]);

            sessionStorage.removeItem("liveMonitoringSessionId");
            sessionStorage.removeItem("currentAnalysisSessionId");

            setMessage(
                "Monitoring session stopped. If the Windows agent is running, stop it separately using Ctrl+C in its terminal."
            );
        } catch (err) {
            console.error("Stop monitoring error:", err);

            setError(
                err.response?.data?.detail ||
                "Failed to stop monitoring."
            );
        } finally {
            setLoading(false);
        }
    };

    const copySessionId = async () => {
        try {
            await navigator.clipboard.writeText(sessionId);
            setMessage("Session ID copied.");
        } catch {
            setError("Could not copy the session ID. Please copy it manually.");
        }
    };

    const totalRecords = logs.length;

    const safeTraffic = logs.filter(
        (log) => log.attack_type === "BENIGN"
    ).length;

    const attacksDetected = logs.filter(
        (log) => log.attack_type !== "BENIGN"
    ).length;

    const attackCounts = {};

    logs.forEach((log) => {
        if (log.attack_type !== "BENIGN") {
            attackCounts[log.attack_type] =
                (attackCounts[log.attack_type] || 0) + 1;
        }
    });

    const highestAttack = Object.keys(attackCounts).length
        ? Object.keys(attackCounts).reduce((a, b) =>
            attackCounts[a] > attackCounts[b] ? a : b
        )
        : "None";

    if (initialLoading) {
        return (
            <div className="container-fluid text-center p-5">
                <div className="spinner-border text-primary" />
                <p className="text-muted mt-3">
                    Loading monitoring data...
                </p>
            </div>
        );
    }

    return (
        <div className="container-fluid">

            <div className="d-flex justify-content-between align-items-center mb-4 flex-wrap gap-3">
                <div>
                    <h2 className="fw-bold">Live Monitoring</h2>
                    <p className="text-muted mb-0">
                        Real-time network traffic and intrusion monitoring
                    </p>
                </div>

                <div className="d-flex gap-2">
                    <button
                        className="btn btn-outline-primary"
                        onClick={() => generateLiveReport(logs)}
                        disabled={logs.length === 0}
                    >
                        📄 Download PDF
                    </button>

                    {isMonitoring ? (
                        <button
                            className="btn btn-danger"
                            onClick={stopMonitoring}
                            disabled={loading}
                        >
                            {loading ? "Stopping..." : "⏹ Stop Monitoring"}
                        </button>
                    ) : (
                        <button
                            className="btn btn-success"
                            onClick={startMonitoring}
                            disabled={loading}
                        >
                            {loading ? "Starting..." : "▶ Start Monitoring"}
                        </button>
                    )}
                </div>
            </div>

            {error && (
                <div className="alert alert-danger">
                    {error}
                </div>
            )}

            {message && (
                <div className="alert alert-info">
                    {message}
                </div>
            )}

            <div className={`alert ${isMonitoring ? "alert-success" : "alert-secondary"}`}>
                <strong>System Status: </strong>
                {isMonitoring
                    ? "🟢 Live monitoring session is active"
                    : "⚪ Monitoring stopped"}
            </div>

            {isMonitoring && sessionId && (
                <div className="card shadow mb-4">
                    <div className="card-body">
                        <h5 className="fw-bold">Windows Local Agent Connection</h5>

                        <p className="text-muted">
                            Enter this session ID when running the local agent
                            on your Windows computer.
                        </p>

                        <div className="d-flex gap-2 flex-wrap align-items-center">
                            <code className="p-2 bg-light rounded text-break">
                                {sessionId}
                            </code>

                            <button
                                className="btn btn-outline-primary btn-sm"
                                onClick={copySessionId}
                            >
                                Copy Session ID
                            </button>
                        </div>

                        <p className="small text-muted mt-3 mb-0">
                            The Python agent must be running separately on
                            your Windows computer to capture its network traffic.
                        </p>
                    </div>
                </div>
            )}

            {!isMonitoring && (
                <div className="alert alert-info">
                    <strong>No active monitoring session.</strong>
                    <br />
                    Click Start Monitoring to create a new session.
                </div>
            )}

            <div className="row">

                <div className="col-md-3 mb-4">
                    <div className="card shadow h-100">
                        <div className="card-body text-center">
                            <h6 className="text-muted">Current Session</h6>
                            <h2 className="text-primary fw-bold">{totalRecords}</h2>
                            <small className="text-muted">Records</small>
                        </div>
                    </div>
                </div>

                <div className="col-md-3 mb-4">
                    <div className="card shadow h-100">
                        <div className="card-body text-center">
                            <h6 className="text-muted">Safe Traffic</h6>
                            <h2 className="text-success fw-bold">{safeTraffic}</h2>
                        </div>
                    </div>
                </div>

                <div className="col-md-3 mb-4">
                    <div className="card shadow h-100">
                        <div className="card-body text-center">
                            <h6 className="text-muted">Threats Detected</h6>
                            <h2 className="text-danger fw-bold">{attacksDetected}</h2>
                        </div>
                    </div>
                </div>

                <div className="col-md-3 mb-4">
                    <div className="card shadow h-100">
                        <div className="card-body text-center">
                            <h6 className="text-muted">Highest Attack</h6>
                            <h5 className="text-danger fw-bold mt-2">
                                {highestAttack}
                            </h5>
                        </div>
                    </div>
                </div>

            </div>

            <div className="card shadow">
                <div className="card-header bg-dark text-white d-flex justify-content-between">
                    <span>🚨 Current Session Security Alerts</span>
                    <span>{logs.length} records</span>
                </div>

                <div className="card-body">
                    {logs.length === 0 ? (
                        <div className="text-center text-muted p-5">
                            <div style={{ fontSize: "40px" }}>🛡️</div>
                            <h5 className="mt-3">No monitoring records yet</h5>
                            <p>
                                Start the Windows local agent to analyze
                                your actual network traffic.
                            </p>
                        </div>
                    ) : (
                        <div className="table-responsive">
                            <table className="table table-hover align-middle">
                                <thead className="table-dark">
                                    <tr>
                                        <th>ID</th>
                                        <th>Time</th>
                                        <th>Attack Type</th>
                                        <th>Source IP</th>
                                        <th>Destination IP</th>
                                        <th>Severity</th>
                                        <th>Status</th>
                                    </tr>
                                </thead>

                                <tbody>
                                    {logs.map((log) => (
                                        <tr key={log.id}>
                                            <td>{log.id}</td>
                                            <td>
                                                {log.created_at
                                                    ? new Date(log.created_at).toLocaleString()
                                                    : "-"}
                                            </td>
                                            <td className="fw-semibold">
                                                {log.attack_type || "-"}
                                            </td>
                                            <td>{log.source_ip || "-"}</td>
                                            <td>{log.destination_ip || "-"}</td>
                                            <td>
                                                <span className={
                                                    log.severity === "High"
                                                        ? "badge bg-danger"
                                                        : log.severity === "Medium"
                                                            ? "badge bg-warning text-dark"
                                                            : "badge bg-success"
                                                }>
                                                    {log.severity || "-"}
                                                </span>
                                            </td>
                                            <td>
                                                {log.attack_type !== "BENIGN" ? (
                                                    <span className="badge bg-danger">
                                                        Threat Detected
                                                    </span>
                                                ) : (
                                                    <span className="badge bg-success">
                                                        Normal
                                                    </span>
                                                )}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}

export default LiveMonitoring;
