#!/usr/bin/env node
/**
 * 本地 OIDC 测试签发方：discovery + JWKS + token。
 *
 * 用于验证 BFF 的 OIDC Resource Server 能校验外部签发的 JWT：
 *   ISSUER_URL=http://host.docker.internal:4010 PORT=4010 \
 *     node scripts/oidc_test_issuer.mjs
 *
 * 只用于本地验收，不提供真实账号体系；生产请替换为 Keycloak 等 IdP。
 */
import http from 'node:http'
import crypto from 'node:crypto'

const PORT = Number(process.env.PORT || 4010)
const ISSUER = String(
  process.env.ISSUER_URL || `http://127.0.0.1:${PORT}`,
).replace(/\/$/, '')

const { privateKey, publicKey } = crypto.generateKeyPairSync('rsa', {
  modulusLength: 2048,
})
const jwk = {
  ...publicKey.export({ format: 'jwk' }),
  kid: 'oidc-e2e',
  use: 'sig',
  alg: 'RS256',
}

function base64url(value) {
  return Buffer.from(value).toString('base64url')
}

function signToken({ subject = 'oidc-e2e', tenantId = 'tenant_oidc', role = 'admin' }) {
  const now = Math.floor(Date.now() / 1000)
  const header = { alg: 'RS256', kid: jwk.kid, typ: 'JWT' }
  const payload = {
    iss: ISSUER,
    sub: subject,
    username: subject,
    tenant_id: tenantId,
    role,
    aud: 'vibe-platform',
    iat: now,
    exp: now + 3600,
  }
  const input = `${base64url(JSON.stringify(header))}.${base64url(JSON.stringify(payload))}`
  const signature = crypto.sign('RSA-SHA256', Buffer.from(input), privateKey)
  return `${input}.${signature.toString('base64url')}`
}

function send(response, status, payload) {
  const body = JSON.stringify(payload)
  response.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
  })
  response.end(body)
}

function readBody(request) {
  return new Promise((resolve) => {
    const chunks = []
    request.on('data', (chunk) => chunks.push(chunk))
    request.on('end', () => {
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}'))
      } catch {
        resolve({})
      }
    })
    request.on('error', () => resolve({}))
  })
}

const server = http.createServer(async (request, response) => {
  const url = new URL(request.url || '/', ISSUER)
  if (request.method === 'GET' && url.pathname === '/health') {
    return send(response, 200, { status: 'ok', issuer: ISSUER })
  }
  if (
    request.method === 'GET' &&
    url.pathname === '/.well-known/openid-configuration'
  ) {
    return send(response, 200, {
      issuer: ISSUER,
      jwks_uri: `${ISSUER}/jwks`,
      token_endpoint: `${ISSUER}/token`,
      authorization_endpoint: `${ISSUER}/authorize`,
      response_types_supported: ['token'],
      subject_types_supported: ['public'],
      id_token_signing_alg_values_supported: ['RS256'],
    })
  }
  if (request.method === 'GET' && url.pathname === '/jwks') {
    return send(response, 200, { keys: [jwk] })
  }
  if (request.method === 'POST' && url.pathname === '/token') {
    const body = await readBody(request)
    const username = String(body.username || 'oidc-e2e')
    const password = String(body.password || 'oidc-e2e')
    if (!username || !password) {
      return send(response, 400, {
        error: 'invalid_request',
        error_description: 'username / password required',
      })
    }
    return send(response, 200, {
      access_token: signToken({ subject: username }),
      token_type: 'Bearer',
      expires_in: 3600,
    })
  }
  return send(response, 404, { error: 'not_found', path: url.pathname })
})

server.listen(PORT, '0.0.0.0', () => {
  console.log(
    `[oidc-test] issuer=${ISSUER} listening=:${PORT} jwks=${ISSUER}/jwks`,
  )
})
