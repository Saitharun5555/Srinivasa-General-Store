# Frontend

Run `npm run dev` for local development and `npm run build` to create the production site in `dist/`.

The production frontend uses same-origin `/api` and `/uploads` paths by default. Set `VITE_API_URL` to the API origin at build time only when hosting the API on a different origin; add the website's HTTPS origin to backend `CORS_ORIGINS`.
