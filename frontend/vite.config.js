"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
var vite_1 = require("vite");
var plugin_react_1 = require("@vitejs/plugin-react");
exports.default = (0, vite_1.defineConfig)(function (_a) {
    var mode = _a.mode;
    var env = (0, vite_1.loadEnv)(mode, '.', 'VITE_');
    var apiTarget = env.VITE_API_PROXY || 'http://127.0.0.1:5000';
    return {
        plugins: [(0, plugin_react_1.default)()],
        server: {
            port: 5173,
            strictPort: true,
            proxy: {
                '/api': apiTarget,
            },
        },
    };
});
