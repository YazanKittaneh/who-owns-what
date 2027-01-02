import React from "react";
import { Helmet } from "react-helmet";
import { t } from "@lingui/macro";
import { withI18n, withI18nProps } from "@lingui/react";
import helpers from "../util/helpers";
import { getSiteOrigin } from "../routes";

const metadata = {
  keywords: t`Chicago housing, property ownership, landlord portfolio, public data, housing research, Who Owns What`,
  description: t`Chicago version of Who Owns What built and maintained by Yazan at yazan.io. Search public property ownership data, portfolios, permits, violations, and related indicators for Chicago.`,
  siteName: t`Who owns what`,
};

export const FB_APP_ID = "";
const ORIGIN_URL = getSiteOrigin();
const SHARE_IMAGE_URL = "https://i.imgur.com/6WL74DZ.png";

type PageProps = {
  title?: string;
  children: React.ReactNode;
};

const Page = withI18n()((props: PageProps & withI18nProps) => {
  const i18n = props.i18n;
  const title = props.title && helpers.titleCase(props.title.trim());
  const fullTitle = title ? `${title} | ${i18n._(t`Who owns what`)}` : i18n._(t`Who owns what`);

  return (
    <>
      <Helmet>
        <title>{fullTitle}</title>
        <meta property="og:title" content={title} />
        <meta name="twitter:title" content={title} />
        <meta name="description" content={i18n._(metadata.description)} />
        <meta name="keywords" content={i18n._(metadata.keywords)} />
        <meta name="author" content="Yazan" />
        <meta property="og:site_name" content={i18n._(metadata.siteName)} />
        <meta property="og:description" content={i18n._(metadata.description)} />
        <meta property="og:url" content={ORIGIN_URL} />
        <meta property="og:image" content={SHARE_IMAGE_URL} />
        <meta property="og:type" content="website" />
        <meta name="twitter:card" content="summary_large_image" />
        <meta name="twitter:description" content={i18n._(metadata.description)} />
        <meta name="twitter:url" content={ORIGIN_URL} />
        <meta name="twitter:image" content={SHARE_IMAGE_URL} />
        <meta name="twitter:image:alt" content={i18n._(metadata.siteName)} />
      </Helmet>
      {props.children}
    </>
  );
});

export default Page;
