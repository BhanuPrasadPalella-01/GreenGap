package flow;

public final class PostcodeRouter extends ProcessFunction<Event, RoutedEvent> {
  @Override
  public void processElement(Event e, Context ctx, Collector<RoutedEvent> out) {
    Region region = e.destPostcode == null ? null : table.find(e.destPostcode);
    if (region == null) {
      dropped.inc();
      return;
    }
    routed.labels(region.name()).inc();
    out.collect(new RoutedEvent(e, region));
  }
}
