import {
  LayoutOutlined,
  PictureOutlined,
  TagsOutlined,
  VideoCameraOutlined,
  ZoomInOutlined,
} from '@ant-design/icons';
import type { ReactNode } from 'react';

export const TYPE_ICON: Record<string, ReactNode> = {
  主图: <PictureOutlined />,
  场景图: <PictureOutlined />,
  细节图: <ZoomInOutlined />,
  卖点图: <TagsOutlined />,
  'A+图': <LayoutOutlined />,
  短视频: <VideoCameraOutlined />,
};
export const ASSET_TYPE_ICON: Record<string, ReactNode> = {
  IMAGE_WHITE_BG: <PictureOutlined />,
  IMAGE_SCENE: <PictureOutlined />,
  IMAGE_SPEC: <LayoutOutlined />,
  IMAGE_DETAIL: <ZoomInOutlined />,
  VIDEO_CLIP: <VideoCameraOutlined />,
  VIDEO_SCENE: <VideoCameraOutlined />,
  GENERATED_IMAGE: <PictureOutlined />,
};
