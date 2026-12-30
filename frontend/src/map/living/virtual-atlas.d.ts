declare module "virtual:myroll-atlas" {
  const plans: Record<
    `rise-${string}-v1`,
    {
      title: string;
      about: string;
      levels: number;
      landscape?: "forest" | "glade" | "garden" | "cliff" | "beach";
      boss?: boolean;
      crawl?: boolean;
      isNew: boolean;
    }
  >;
  export default plans;
}
