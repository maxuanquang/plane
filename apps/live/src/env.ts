/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as dotenv from "dotenv";
import { z } from "zod";

dotenv.config();

// Environment variable validation
const envSchema = z.object({
  SSO_MODE: z.enum(["off", "required"]).default("off"),
  SSO_EXPECTED_MODE: z.enum(["off", "required"]).optional(),
  WEB_URL: z.string().optional(),
  SESSION_COOKIE_NAME: z.string().default("session-id"),
  APP_VERSION: z.string().default("1.0.0"),
  HOSTNAME: z.string().optional(),
  PORT: z.string().default("3000"),
  API_BASE_URL: z.string().url("API_BASE_URL must be a valid URL"),
  // CORS configuration
  CORS_ALLOWED_ORIGINS: z.string().default(""),
  // Live running location
  LIVE_BASE_PATH: z.string().default("/live"),
  // Compression options
  COMPRESSION_LEVEL: z.string().default("6").transform(Number),
  COMPRESSION_THRESHOLD: z.string().default("5000").transform(Number),
  // secret
  LIVE_SERVER_SECRET_KEY: z.string(),
  // Redis configuration
  REDIS_HOST: z.string().optional(),
  REDIS_PORT: z.string().default("6379").transform(Number),
  REDIS_URL: z.string().optional(),
});

const validateEnv = () => {
  const result = envSchema.safeParse(process.env);
  if (!result.success) {
    console.error("❌ Invalid environment variables:", JSON.stringify(result.error.format(), null, 4));
    process.exit(1);
  }
  if (result.data.SSO_EXPECTED_MODE && result.data.SSO_EXPECTED_MODE !== process.env.SSO_MODE)
    throw new Error("SSO_MODE must explicitly match SSO_EXPECTED_MODE");
  if (result.data.SSO_MODE === "required") {
    if (!result.data.SESSION_COOKIE_NAME || result.data.SESSION_COOKIE_NAME === "admin-session-id")
      throw new Error("SSO requires distinct web and admin cookie names");
    const web = result.data.WEB_URL;
    if (!web || !web.startsWith("https://") || new URL(web).origin !== web)
      throw new Error("SSO requires an HTTPS WEB_URL origin");
    const api = new URL(result.data.API_BASE_URL);
    if (
      !["http:", "https:"].includes(api.protocol) ||
      api.username ||
      api.password ||
      api.search ||
      api.hash ||
      api.pathname !== "/"
    )
      throw new Error("Invalid API origin");
  }
  return result.data;
};

export const env = validateEnv();
