export default {
  devIndicators: false,
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/favicon.ico", destination: "/lens.svg" }];
  },
};
