// Netlify: 0 skips; 1 builds. Never invoke deploy hooks during development.
process.exit(process.env.CONTEXT === "production" ? 1 : 0);
