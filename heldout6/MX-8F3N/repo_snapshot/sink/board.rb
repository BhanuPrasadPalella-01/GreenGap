class BoardSink
  RETRIES = 4

  def push(rows)
    rows.each_slice(1000) { |s| with_retry(RETRIES) { @db.upsert(:dwell_board, s, key: :tray_id) } }
  end
end
