import React from "react";
import { Link, useLocation } from "react-router-dom";
import { Plural, Trans } from "@lingui/macro";
import { CSVDownloader } from "react-papaparse";
import { Button } from "@justfixnyc/component-library";

import Page from "components/Page";
import AddressSearch, { AddressNotFoundError, SearchAddress } from "components/AddressSearch";
import APIClient from "components/APIClient";
import {
  AddressRecord,
  OwnerAreaSearchOwner,
  OwnerAreaSearchParcel,
  OwnerAreaSearchResults,
} from "components/APIDataTypes";
import OwnerSearchMap from "components/OwnerSearchMap";
import ParcelPreviewModal from "components/ParcelPreviewModal";
import LegalFooter from "components/LegalFooter";
import {
  createRouteForAddressPage,
  createRouteForOwnerPage,
  createRouteForSavedListsPage,
} from "routes";
import { HTTPError } from "error-reporting";
import { parseLocaleFromPath } from "i18n";
import { isLegacyPath } from "components/WowzaToggle";
import { isSavedNearbyItem, removeSavedNearbyItem, saveNearbyOwner } from "util/savedNearbyLists";

import "styles/FindOwnersPage.css";

type BuildingTypeOption = {
  value: string;
  label: string;
};

type PortfolioSizeOption = {
  value: string;
  label: string;
  min: number;
  max: number | null;
};

const BUILDING_TYPE_OPTIONS: BuildingTypeOption[] = [
  { value: "single_family", label: "Single-family" },
  { value: "two_flat", label: "Two-flat" },
  { value: "three_flat", label: "Three-flat" },
  { value: "multi_family", label: "Multi-family (4+)" },
  { value: "condo", label: "Condo / co-op" },
  { value: "commercial", label: "Commercial / mixed use" },
];

const PORTFOLIO_SIZE_OPTIONS: PortfolioSizeOption[] = [
  { value: "any", label: "Any portfolio size", min: 1, max: null },
  { value: "1", label: "1 parcel", min: 1, max: 1 },
  { value: "2_5", label: "2-5 parcels", min: 2, max: 5 },
  { value: "6_20", label: "6-20 parcels", min: 6, max: 20 },
  { value: "21_50", label: "21-50 parcels", min: 21, max: 50 },
  { value: "50_plus", label: "50+ parcels", min: 50, max: null },
];

const MIN_RADIUS_M = 5;
const MAX_RADIUS_M = 2000;
const RESULT_LIMIT = 20;
const COOK_COUNTY = "Cook";
const COOK_COUNTY_FIPS = "17031";

function formatAddress(address?: string | null, pin?: string) {
  return address || pin || "Unknown parcel";
}

function formatMailing(owner: OwnerAreaSearchOwner) {
  return [owner.mailing_address, owner.mailing_city, owner.mailing_state, owner.mailing_zip]
    .filter(Boolean)
    .join(owner.mailing_address ? ", " : " ");
}

function formatRadiusLabel(radiusM: number) {
  if (radiusM < 1000) return `${radiusM}m`;
  const kmValue = radiusM / 1000;
  return `${Number.isInteger(kmValue) ? kmValue : kmValue.toFixed(1)}km`;
}

function splitAddressAndUnit(address?: string | null) {
  const fullAddress = (address || "").trim();
  const match = fullAddress.match(
    /^(.*?\b(?:AVE|AV|ST|RD|DR|BLVD|CT|CIR|PL|TER|PKWY|HWY|WAY|LN))\s+(.+)$/i
  );

  if (!match) {
    return { address: fullAddress, unit: "" };
  }

  return {
    address: match[1].trim(),
    unit: match[2].trim(),
  };
}

const FindOwnersPage: React.FC = () => {
  const location = useLocation();
  const locale = parseLocaleFromPath(location.pathname) || undefined;
  const legacy = isLegacyPath(location.pathname);

  // A new object for every submit, so searching the same address again retries it.
  const [search, setSearch] = React.useState<{ pin: string } | null>(null);
  const [radiusM, setRadiusM] = React.useState<number>(250);
  const [buildingTypes, setBuildingTypes] = React.useState<string[]>(
    BUILDING_TYPE_OPTIONS.map((option) => option.value)
  );
  const [portfolioSize, setPortfolioSize] = React.useState<string>("any");
  const [data, setData] = React.useState<OwnerAreaSearchResults | null>(null);
  const [isLoading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<React.ReactNode>(null);
  const [selectedParcel, setSelectedParcel] = React.useState<OwnerAreaSearchParcel | null>(null);
  const [selectedOwner, setSelectedOwner] = React.useState<OwnerAreaSearchOwner | null>(null);
  const [selectedParcelDetail, setSelectedParcelDetail] = React.useState<AddressRecord | null>(
    null
  );
  const [isParcelDetailLoading, setParcelDetailLoading] = React.useState(false);
  const [, setSavedVersion] = React.useState(0);

  const selectedPortfolioSize =
    PORTFOLIO_SIZE_OPTIONS.find((option) => option.value === portfolioSize) ||
    PORTFOLIO_SIZE_OPTIONS[0];

  React.useEffect(() => {
    if (!search) {
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    APIClient.searchOwnersByArea({
      pin: search.pin,
      radiusM,
      buildingTypes,
      minParcels: selectedPortfolioSize.min,
      maxParcels: selectedPortfolioSize.max,
      limit: RESULT_LIMIT,
    })
      .then((result) => {
        if (!cancelled) {
          setData(result);
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setData(null);
          // The address exists but has no mapped parcel; the page says so itself.
          if (e instanceof HTTPError && e.status === 404) return;
          setError(<Trans>We could not load nearby owners. Please try again in a moment.</Trans>);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [search, radiusM, buildingTypes, selectedPortfolioSize.min, selectedPortfolioSize.max]);

  const handleAddressSubmit = React.useCallback(
    (searchAddress: SearchAddress, searchError: any) => {
      if (searchError) {
        // Drop the previous search, which could still be loading.
        setSearch(null);
        setLoading(false);
        setData(null);
        setError(
          searchError instanceof AddressNotFoundError ? (
            <Trans>No matching address found.</Trans>
          ) : (
            <Trans>We could not search for that address. Please try again in a moment.</Trans>
          )
        );
        return;
      }

      if (!searchAddress.pin) {
        return;
      }

      setSearch({ pin: searchAddress.pin });
    },
    []
  );

  const toggleBuildingType = React.useCallback((value: string) => {
    setBuildingTypes((current) =>
      current.includes(value) ? current.filter((entry) => entry !== value) : current.concat(value)
    );
  }, []);

  React.useEffect(() => {
    if (!selectedParcel?.pin) {
      setSelectedParcelDetail(null);
      setParcelDetailLoading(false);
      return;
    }

    let cancelled = false;
    setParcelDetailLoading(true);

    APIClient.searchForAddress({
      pin: selectedParcel.pin,
      housenumber: "",
      streetname: "",
      city: "",
      state: "",
      zip: "",
    })
      .then((result) => {
        if (!cancelled) {
          setSelectedParcelDetail(result.addrs[0] || null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSelectedParcelDetail(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setParcelDetailLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedParcel?.pin]);

  const handleCloseParcelModal = React.useCallback(() => {
    setSelectedParcel(null);
    setSelectedOwner(null);
    setSelectedParcelDetail(null);
    setParcelDetailLoading(false);
  }, []);

  const ownerExportRows = React.useMemo(
    () =>
      (data?.result || []).map((owner) => ({
        owner_key: owner.owner_key,
        owner_id: owner.owner_id || "",
        owner_name: owner.owner_name || "",
        mailing_address: owner.mailing_address || "",
        mailing_city: owner.mailing_city || "",
        mailing_state: owner.mailing_state || "",
        mailing_zip: owner.mailing_zip || "",
        mailing_full: formatMailing(owner),
        parcel_count: owner.parcel_count || 0,
        nearest_distance_m: owner.nearest_distance_m ?? "",
        same_owner: owner.same_owner,
        building_types: owner.building_type_counts
          .map((entry) => `${entry.building_type_label} (${entry.parcel_count || 0})`)
          .join(" | "),
        parcel_pins: owner.parcels.map((parcel) => parcel.pin).join(", "),
        parcel_addresses: owner.parcels
          .map((parcel) => formatAddress(parcel.address, parcel.pin))
          .join(" | "),
      })),
    [data]
  );

  const propstreamExportRows = React.useMemo(
    () =>
      (data?.result || []).flatMap((owner) =>
        owner.parcels.map((parcel) => {
          const addressParts = splitAddressAndUnit(parcel.address);
          return {
            "Owner Name": owner.owner_name || "",
            "Owner Mailing Address": owner.mailing_address || "",
            "Owner Mailing City": owner.mailing_city || "",
            "Owner Mailing State": owner.mailing_state || "",
            "Owner Mailing Zip": owner.mailing_zip || "",
            Address: addressParts.address,
            "Unit#": addressParts.unit,
            City: parcel.city || "",
            State: parcel.state || "",
            Zip: parcel.zip || "",
            County: COOK_COUNTY,
            FIPS: COOK_COUNTY_FIPS,
          };
        })
      ),
    [data]
  );

  const toggleSavedOwner = React.useCallback(
    (owner: OwnerAreaSearchOwner) => {
      const ownerType = owner.owner_id ? "id" : "name";
      const ownerKey = owner.owner_id || owner.owner_name || owner.owner_key;
      const key = `owner:${ownerType}:${ownerKey}`;

      if (isSavedNearbyItem(key)) {
        removeSavedNearbyItem(key);
      } else {
        saveNearbyOwner({
          ownerType,
          ownerKey,
          ownerName: owner.owner_name || "Unknown owner",
          mailingAddress: formatMailing(owner),
          parcelCount: owner.parcel_count || 0,
          parcelPins: owner.parcels.map((parcel) => parcel.pin),
          sourcePin: search?.pin || "",
          nearestDistanceM: owner.nearest_distance_m ?? null,
        });
      }

      setSavedVersion((value) => value + 1);
    },
    [search]
  );

  return (
    <Page title="Find owners">
      <div className="FindOwnersPage Page">
        <section className="FindOwnersPage__intro card">
          <div>
            <p className="FindOwnersPage__eyebrow">
              <Trans>Nearby owner search</Trans>
            </p>
            <h1>
              <Trans>Find nearby owners from one address</Trans>
            </h1>
            <p>
              <Trans>
                Search a Chicago address, review nearby owners within the default 250m radius, then
                export a PropStream-ready CSV without APN/PIN columns.
              </Trans>
            </p>
            <ol className="FindOwnersPage__processList">
              <li>
                <Trans>Enter an address, like 833 W Newport.</Trans>
              </li>
              <li>
                <Trans>Adjust radius, building type, or portfolio filters if needed.</Trans>
              </li>
              <li>
                <Trans>Download the no-APN PropStream export or the full owner research CSV.</Trans>
              </li>
            </ol>
          </div>
          <div className="FindOwnersPage__actions">
            <Link to={createRouteForSavedListsPage(locale, legacy)}>
              <Trans>Open saved lists</Trans>
            </Link>
          </div>
        </section>

        <section className="FindOwnersPage__controls card">
          <div className="FindOwnersPage__searchBlock">
            <AddressSearch
              labelText={<Trans>Search a Chicago address</Trans>}
              labelClass="text-assistive"
              onFormSubmit={handleAddressSubmit}
              showSubmitButton
              submitButtonText={<Trans>Search area</Trans>}
            />
          </div>

          <div className="FindOwnersPage__filterGrid">
            <div className="FindOwnersPage__filterGroup">
              <label className="FindOwnersPage__filterLabel" htmlFor="radius-slider">
                <Trans>Radius</Trans>
              </label>
              <div className="FindOwnersPage__sliderBlock">
                <div className="FindOwnersPage__sliderValue">{formatRadiusLabel(radiusM)}</div>
                <input
                  id="radius-slider"
                  className="FindOwnersPage__slider"
                  type="range"
                  min={MIN_RADIUS_M}
                  max={MAX_RADIUS_M}
                  step={5}
                  value={radiusM}
                  onChange={(event) => setRadiusM(Number(event.target.value))}
                />
                <div className="FindOwnersPage__sliderScale">
                  <span>5m</span>
                  <span>250m</span>
                  <span>2km</span>
                </div>
              </div>
            </div>

            <div className="FindOwnersPage__filterGroup">
              <label className="FindOwnersPage__filterLabel" htmlFor="portfolio-size-select">
                <Trans>Portfolio size</Trans>
              </label>
              <select
                id="portfolio-size-select"
                className="form-select"
                value={portfolioSize}
                onChange={(event) => setPortfolioSize(event.target.value)}
              >
                {PORTFOLIO_SIZE_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="FindOwnersPage__filterGroup FindOwnersPage__filterGroup--wide">
              <span className="FindOwnersPage__filterLabel">
                <Trans>Building types</Trans>
              </span>
              <div className="FindOwnersPage__checkboxGrid">
                {BUILDING_TYPE_OPTIONS.map((option) => (
                  <label key={option.value}>
                    <input
                      type="checkbox"
                      checked={buildingTypes.includes(option.value)}
                      onChange={() => toggleBuildingType(option.value)}
                    />
                    <span>{option.label}</span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        </section>

        {error ? (
          <section className="FindOwnersPage__empty card" role="alert">
            <p>{error}</p>
          </section>
        ) : !search ? (
          <section className="FindOwnersPage__empty card">
            <p>
              <Trans>Search an address to load nearby owners and parcels on the map.</Trans>
            </p>
          </section>
        ) : isLoading ? (
          <section className="FindOwnersPage__empty card">
            <p>
              <Trans>Loading nearby owners...</Trans>
            </p>
          </section>
        ) : data?.seed ? (
          <>
            <section className="FindOwnersPage__summary card">
              <div className="FindOwnersPage__summaryContent">
                <div>
                  <p className="FindOwnersPage__eyebrow">
                    <Trans>Search center</Trans>
                  </p>
                  <h2>{formatAddress(data.seed.address, data.seed.pin)}</h2>
                  <p>
                    {data.result.length} <Trans>owners found</Trans>
                    {data.result.length === RESULT_LIMIT ? " • result limit reached" : ""}
                  </p>
                </div>
                {ownerExportRows.length > 0 && (
                  <div className="FindOwnersPage__exportButtons">
                    <CSVDownloader
                      data={propstreamExportRows}
                      filename={`find-owners-${data.seed.pin}-propstream-no-apn`}
                    >
                      <Button labelText="Export PropStream CSV" variant="primary" size="small" />
                    </CSVDownloader>
                    <CSVDownloader
                      data={ownerExportRows}
                      filename={`find-owners-${data.seed.pin}-owners-full`}
                    >
                      <Button labelText="Export full owners CSV" variant="secondary" size="small" />
                    </CSVDownloader>
                  </div>
                )}
              </div>
            </section>

            <div className="FindOwnersPage__resultsLayout">
              <div className="FindOwnersPage__map card">
                <OwnerSearchMap
                  seed={data.seed}
                  owners={data.result}
                  radiusM={radiusM}
                  onParcelClick={(owner, parcel) => {
                    setSelectedOwner(owner);
                    setSelectedParcel(parcel);
                  }}
                />
              </div>

              <section className="FindOwnersPage__results card">
                <h2>
                  <Trans>Matching owners</Trans>
                </h2>
                {data.result.length === 0 ? (
                  <p>
                    <Trans>No owners matched the current filters in this search area.</Trans>
                  </p>
                ) : (
                  <div className="FindOwnersPage__ownerList">
                    {data.result.map((owner) => (
                      <article key={owner.owner_key} className="FindOwnersPage__ownerCard">
                        <div className="FindOwnersPage__ownerHeader">
                          <div>
                            <h3>
                              <Link
                                to={createRouteForOwnerPage(
                                  {
                                    ownerType: owner.owner_id ? "id" : "name",
                                    ownerKey: owner.owner_id || owner.owner_name || owner.owner_key,
                                    locale,
                                  },
                                  legacy
                                )}
                              >
                                {owner.owner_name || owner.owner_key}
                              </Link>
                            </h3>
                            <p>{formatMailing(owner) || "N/A"}</p>
                          </div>
                          <div className="FindOwnersPage__ownerMeta">
                            <span>
                              <Plural
                                value={owner.parcel_count || 0}
                                one="# parcel"
                                other="# parcels"
                              />
                            </span>
                            <span>
                              <Trans>Nearest {owner.nearest_distance_m ?? "?"}m</Trans>
                            </span>
                            {owner.same_owner && (
                              <span className="FindOwnersPage__sameOwnerBadge">
                                <Trans>Same owner</Trans>
                              </span>
                            )}
                          </div>
                        </div>
                        <p className="FindOwnersPage__buildingTypes">
                          {owner.building_type_counts
                            .map(
                              (entry) => `${entry.building_type_label} (${entry.parcel_count || 0})`
                            )
                            .join(" • ")}
                        </p>
                        <div className="FindOwnersPage__ownerActions">
                          <button type="button" onClick={() => toggleSavedOwner(owner)}>
                            {isSavedNearbyItem(
                              `owner:${owner.owner_id ? "id" : "name"}:${
                                owner.owner_id || owner.owner_name || owner.owner_key
                              }`
                            ) ? (
                              <Trans>Remove from saved</Trans>
                            ) : (
                              <Trans>Save owner</Trans>
                            )}
                          </button>
                        </div>
                        <div className="FindOwnersPage__parcelLinks">
                          {owner.parcels.slice(0, 6).map((parcel) => (
                            <Link
                              key={parcel.pin}
                              to={createRouteForAddressPage({ pin: parcel.pin, locale }, legacy)}
                            >
                              {formatAddress(parcel.address, parcel.pin)}
                            </Link>
                          ))}
                          {owner.parcels.length > 6 && (
                            <span>
                              <Trans>+{owner.parcels.length - 6} more parcels</Trans>
                            </span>
                          )}
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </div>
          </>
        ) : (
          <section className="FindOwnersPage__empty card">
            <p>
              <Trans>No mapped parcel was available for that address.</Trans>
            </p>
          </section>
        )}

        <ParcelPreviewModal
          showModal={Boolean(selectedParcel && selectedOwner)}
          parcel={selectedParcel}
          owner={selectedOwner}
          detailAddr={selectedParcelDetail}
          isLoading={isParcelDetailLoading}
          propertyHref={
            selectedParcel
              ? createRouteForAddressPage({ pin: selectedParcel.pin, locale }, legacy)
              : "#"
          }
          onClose={handleCloseParcelModal}
        />

        <LegalFooter />
      </div>
    </Page>
  );
};

export default FindOwnersPage;
