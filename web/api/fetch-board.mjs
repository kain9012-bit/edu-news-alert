// 교육청 게시판을 서울에서 대신 받아 주는 중계.
//
// 한국 공공기관 사이트 상당수가 해외 IP를 막는다. GitHub Actions는 미국에서
// 돌기 때문에 기관이 하나씩 차례로 막히고 있다(세종 9/7, 인천·충북 9/28 확인).
// 막히는 방식도 제각각이다 — 연결 자체가 안 되기도 하고, 200을 주면서 목록만
// 비워 보내기도 한다. 그래서 기관을 하나씩 등록하는 대신 전부 이 길로 보낸다.
//
// 이 함수는 vercel.json의 regions=["icn1"] 덕에 서울에서 실행되므로 한국 IP를 쓴다.
// 아무 주소나 받아 주면 공개 프록시가 되므로 수집 대상 기관 주소만 통과시킨다.

import https from "node:https";
import tls from "node:tls";

const ALLOWED_HOSTS = new Set([
  "www.moe.go.kr", // 교육부
  "www.jbe.go.kr", // 전북
  "enews.sen.go.kr", // 서울
  "www.goe.go.kr", // 경기
  "www.pen.go.kr", // 부산
  "www.dge.go.kr", // 대구
  "www.ice.go.kr", // 인천
  "www.jngjedu.kr", // 전남광주통합
  "www.dje.go.kr", // 대전
  "use.go.kr", // 울산
  "www.sje.go.kr", // 세종
  "gwe.go.kr", // 강원
  "www.gwe.go.kr",
  "www.cbe.go.kr", // 충북
  "news.cne.go.kr", // 충남
  "www.gbe.kr", // 경북
  "www.gne.go.kr", // 경남
  "www.jje.go.kr", // 제주
]);

// 쿠키가 없으면 SSO 화면으로 튕겨내는 사이트. 본 요청 전에 같은 호출 안에서
// 아래 주소들을 먼저 훑어 세션을 만든 뒤, 받은 쿠키를 그대로 붙여 보낸다.
// (수집기 쪽 예열은 직접 나가므로 중계를 거치면 쿠키가 따로 놀아 소용이 없다.)
const WARMUP = {
  "www.dge.go.kr": [
    "https://www.dge.go.kr/",
    "https://www.dge.go.kr/main/main.do",
    "https://www.dge.go.kr/main/sso/index.do",
  ],
};

// 중간 인증서를 빼고 보내는 사이트(강원 2026-11-28경부터). 검증은 끄지 않고,
// 사이트 인증서의 AIA에 적힌 중간 인증서와 그 위 루트를 보충해서 검증한다.
// (crawler/certs/extra-ca.pem과 같은 내용)
const EXTRA_CA_HOSTS = new Set(["gwe.go.kr", "www.gwe.go.kr"]);
const EXTRA_CA = [
  // TuringSign RSA Secure CA 3 (~2029-02-24)
  `-----BEGIN CERTIFICATE-----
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
q844uBGWG1x5SiE/YG0S/Ew=
-----END CERTIFICATE-----`,
  // OISTE Server Root RSA G1 (~2048-05-24)
  `-----BEGIN CERTIFICATE-----
MIIFgzCCA2ugAwIBAgIQVaXZZ5Qoxu0M+ifdWwFNGDANBgkqhkiG9w0BAQwFADBLMQswCQYD
VQQGEwJDSDEZMBcGA1UECgwQT0lTVEUgRm91bmRhdGlvbjEhMB8GA1UEAwwYT0lTVEUgU2Vy
dmVyIFJvb3QgUlNBIEcxMB4XDTIzMDUzMTE0MzcxNloXDTQ4MDUyNDE0MzcxNVowSzELMAkG
A1UEBhMCQ0gxGTAXBgNVBAoMEE9JU1RFIEZvdW5kYXRpb24xITAfBgNVBAMMGE9JU1RFIFNl
cnZlciBSb290IFJTQSBHMTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAKqu9KuC
z/vlNwvn1ZatkOhLKdxVYOPMvLO8LZK55KN68YG0nnJyQ98/qwsmtO57Gmn7KNByXEptaZnw
Yx4M0rH/1ow00O7brEi56rAUjtgHqSSY3ekJvqgiG1k50SeH3BzN+Puz6+mTeO0Pzjd8Jndu
odgsIUzkik/HEzxux9UTl7Ko2yRpg1bTacuCErudG/L4NPKYKyqOBGf244ehHa1uzjZ0Dl4z
O8vbUZeUapU8zhhabkvG/AePLhq5SvdkNCncpo1Q4Y2LS+VIG24ugBA/5J8bZT8RtOpXaZ+0
AOuFJJkk9SGdl6r7NH8CaxWQrbueWhl/pIzY+m0o/DjH40ytas7ZTpOSjswMZ78LS5bOZmdT
aMsXEY5Z96ycG7mOaES3GK/m5Q9l3JUJsJMStR8+lKXHiHUhsd4JJCpM4rzsTGdHwimIuQq6
+cF0zowYJmXa92/GjHtoXAvuY8BeS/FOzJ8vD+HomnqT8eDI278n5mUpezbgMxVz8p1rhAho
KzYHKyfMeNhqhw5HdPSqoBNdZH702xSu+zrkL8Fl47l6QGzwBrd7KJvX4V84c5Ss2XCTLdyE
r0YconosP4EmQufU2MVshGYRi3drVByjtdgQ8K4p92cIiBdcuJd5z+orKu5YM+Vt6SmqZQEN
ghPsJQtdLEByFSnTkCz3GkPVavBpAgMBAAGjYzBhMA8GA1UdEwEB/wQFMAMBAf8wHwYDVR0j
BBgwFoAU8snBDw1jALvsRQ5KH7WxszbNDo0wHQYDVR0OBBYEFPLJwQ8NYwC77EUOSh+1sbM2
zQ6NMA4GA1UdDwEB/wQEAwIBhjANBgkqhkiG9w0BAQwFAAOCAgEANGd5sjrG5T33I3K5Ce+S
rScfoE4KsvXaFwyihdJ+klH9FWXXXGtkFu6KRcoMQzZENdl//nk6HOjG5D1rd9QhEOP28yBO
qb6J8xycqd+8MDoX0TJD0KqKchxRKEzdNsjkLWd9kYccnbz8qyiWXmFcuCIzGEgWUOrKL+ml
Sdx/PKQZvDatkuK59EvV6wit53j+F8Bdh3foZ3dPAGav9LEDOr4SfEE15fSmG0eLy3n31r8X
bk5l8PjaV8GUgeV6Vg27Rn9vkf195hfkgSe7BYhW3SCl95gtkRlpMV+bMPKZrXJAlszYd2ab
tNUOshD+FKrDgHGdPY3ofRRsYWSGRqbXVMW215AWRqWFyp464+YTFrYVI8ypKVL9AMb2kI5W
j4kI3Zaq5tNqqYY19tVFeEJKRvwDyF7YZvZFZSS0vod7VSCd9521Kvy5YhnLbDuv0204bKt7
ph6N/Ome/msVuduCmsuY33OhkKCgxeDoAaijFJzIwZqsFVAzje18KotzlUBDJvyBpCpfOZC3
J8tRd/iWkx7P8nd9H0aTolkelUTFLXVksNb54Dxp6gS1HAviRkRNQzuXSXERvSS2wq1yVAb+
axj5d9spLFKebXd7Yv0PTY6YMjAwcRLWJTXjn/hvnLXrahut6hDTlhZyBiElxky8j3C7DORe
IoMt0r7+hVu05L0=
-----END CERTIFICATE-----`,
];

// fetch는 인증서를 더 넣을 수 없어서 이 사이트들만 https 모듈로 받는다.
function fetchWithExtraCa(url, headers, signal, redirects = 5) {
  return new Promise((resolve, reject) => {
    const req = https.get(
      url,
      { headers, signal, ca: [...tls.rootCertificates, ...EXTRA_CA] },
      (res) => {
        const status = res.statusCode || 502;
        if (status >= 300 && status < 400 && res.headers.location && redirects > 0) {
          res.resume();
          const next = new URL(res.headers.location, url);
          if (!ALLOWED_HOSTS.has(next.hostname)) {
            reject(new Error(`허용되지 않은 곳으로 이동: ${next.hostname}`));
            return;
          }
          resolve(fetchWithExtraCa(next, headers, signal, redirects - 1));
          return;
        }
        const chunks = [];
        let size = 0;
        res.on("data", (chunk) => {
          size += chunk.length;
          if (size > MAX_BYTES) {
            req.destroy(new Error("응답이 너무 큽니다."));
            return;
          }
          chunks.push(chunk);
        });
        res.on("end", () =>
          resolve({
            status,
            contentType: res.headers["content-type"] || "",
            buffer: Buffer.concat(chunks),
          })
        );
        res.on("error", reject);
      }
    );
    req.on("error", reject);
  });
}

const FETCH_TIMEOUT_MS = 25_000;
const MAX_BYTES = 8_000_000;

function collectCookies(response, jar) {
  const raw = response.headers.getSetCookie?.() ?? [];
  for (const line of raw) {
    const [pair] = line.split(";");
    const index = pair.indexOf("=");
    if (index > 0) jar.set(pair.slice(0, index).trim(), pair.slice(index + 1).trim());
  }
}

async function warmUp(hostname, headers, signal) {
  const urls = WARMUP[hostname];
  if (!urls) return "";
  const jar = new Map();
  for (const url of urls) {
    try {
      const res = await fetch(url, {
        headers: { ...headers, ...(jar.size ? { Cookie: cookieHeader(jar) } : {}) },
        redirect: "follow",
        signal,
      });
      collectCookies(res, jar);
      await res.arrayBuffer(); // 연결을 확실히 닫는다
    } catch {
      // 예열 실패는 치명적이지 않다. 본 요청에서 판가름난다.
    }
  }
  return cookieHeader(jar);
}

function cookieHeader(jar) {
  return [...jar].map(([k, v]) => `${k}=${v}`).join("; ");
}

export const config = { maxDuration: 40 };

function text(body, status) {
  return new Response(body, {
    status,
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
  });
}

export async function GET(request) {
  const raw = new URL(request.url).searchParams.get("url");
  if (!raw) return text("url 쿼리 값이 필요합니다.", 400);

  let target;
  try {
    target = new URL(raw);
  } catch {
    return text("주소 형식이 올바르지 않습니다.", 400);
  }
  if (target.protocol !== "https:" && target.protocol !== "http:") {
    return text("http(s)만 허용합니다.", 400);
  }
  if (!ALLOWED_HOSTS.has(target.hostname)) {
    return text(`허용되지 않은 주소입니다: ${target.hostname}`, 403);
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  const baseHeaders = {
    "User-Agent":
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
  };
  try {
    if (EXTRA_CA_HOSTS.has(target.hostname)) {
      const got = await fetchWithExtraCa(target, baseHeaders, controller.signal);
      return new Response(got.buffer, {
        status: got.status,
        headers: {
          "Content-Type": got.contentType || "text/html; charset=utf-8",
          "Cache-Control": "no-store",
          "X-Proxy-Region": process.env.VERCEL_REGION || "unknown",
        },
      });
    }
    const cookie = await warmUp(target.hostname, baseHeaders, controller.signal);
    const upstream = await fetch(target, {
      signal: controller.signal,
      redirect: "follow",
      headers: cookie ? { ...baseHeaders, Cookie: cookie } : baseHeaders,
    });
    const buffer = await upstream.arrayBuffer();
    if (buffer.byteLength > MAX_BYTES) return text("응답이 너무 큽니다.", 502);
    return new Response(buffer, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") || "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Proxy-Region": process.env.VERCEL_REGION || "unknown",
      },
    });
  } catch (error) {
    return text(`가져오기 실패: ${error.name} ${error.message}`, 502);
  } finally {
    clearTimeout(timer);
  }
}
