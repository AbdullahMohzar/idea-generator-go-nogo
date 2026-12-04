import React from "react";

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || "Unexpected UI error" };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="app-shell">
          <div className="card alert alert-error">
            <h2>Something went wrong</h2>
            <p>{this.state.message}</p>
            <button onClick={() => this.setState({ hasError: false, message: "" })}>
              Reload view
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
