package flow;

public final class EventNormaliser implements MapFunction<GenericRecord, Event> {
  @Override
  public Event map(GenericRecord in) {
    Event e = new Event();
    e.parcelId = text(in, "parcel_id");
    e.scannedAt = (Long) in.get("scanned_at");
    e.depot = text(in, "depot");
    e.destPostcode = text(in, "dest_pc");
    return e;
  }

  private static String text(GenericRecord in, String field) {
    if (!in.hasField(field) || in.get(field) == null) {
      return null;
    }
    return in.get(field).toString().trim();
  }
}
