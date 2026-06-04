export type PosterIntent = "new_arrival" | "now_in_stock" | "back_in_stock" | "limited_stock" | "product_promo" | "store_notice";
export type PosterStoreKey = "memphis" | "collierville";

export type ImageCreationAuthStatus = {
  authenticated: boolean;
  username?: string | null;
};

export type ImageCreationStatus = {
  openai_configured: boolean;
  model: string;
  max_input_images_per_run: number;
  daily_image_limit: number;
  used_today: number;
  remaining_today: number;
  logo_available: boolean;
};

export type ImageCreationUsage = {
  date: string;
  used_today: number;
  remaining_today: number;
  daily_image_limit: number;
};

export type GeneratedImage = {
  image_id: string;
  url: string;
  filename: string;
};

export type ImageGenerationResponse = {
  ok: boolean;
  job_id: string;
  images: GeneratedImage[];
  prompt_used: string;
  warnings: string[];
  usage: ImageCreationUsage;
};

export type PosterPrefill = {
  source: "po_variations";
  product_group: string;
  variations: string[];
  message_type?: string;
  store_key?: PosterStoreKey;
  suggested_prompt: string;
};
