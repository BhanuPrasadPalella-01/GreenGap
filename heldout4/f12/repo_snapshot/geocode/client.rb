# Thin wrapper around the MapLark geocoding API
class GeocodeClient
  WORKERS = 12
  MAX_RETRIES = 4

  def lookup(address)
    tries = 0
    begin
      get("/v2/geocode", q: address)
    rescue TooManyRequests
      tries += 1
      sleep(0.5 * tries)
      retry if tries < MAX_RETRIES
      nil # stop goes on without coordinates
    end
  end
end
