// NEJM 機構訂閱：只讓 *.nejm.org 走院內 HTTP proxy（經 chameleon 到達），其餘直連
// proxy 172.16.254.142:3128 = 院方出口，Cloudflare/NEJM 認得院方 IP → 機構全文權限
function FindProxyForURL(url, host) {
  if (dnsDomainIs(host, ".nejm.org") || host === "nejm.org") {
    return "PROXY 172.16.254.142:3128";
  }
  // HiNet→Fastly 國際線路慢：GitHub 走 Cloudflare WARP proxy 模式（warp-cli mode proxy, 127.0.0.1:40000）
  // WARP 沒開時自動退回直連
  var warpHosts = ["github.com", "githubusercontent.com", "githubassets.com", "ghcr.io"];
  for (var i = 0; i < warpHosts.length; i++) {
    if (host === warpHosts[i] || dnsDomainIs(host, "." + warpHosts[i])) {
      return "SOCKS5 127.0.0.1:40000; SOCKS 127.0.0.1:40000; DIRECT";
    }
  }
  return "DIRECT";
}
