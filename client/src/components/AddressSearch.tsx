import React from "react";
import Downshift, {
  DownshiftInterface,
  GetInputPropsOptions,
  ControllerStateAndHelpers,
} from "downshift";

import "../styles/AddressSearch.css";

const GeoDownshift = Downshift as DownshiftInterface<SearchAddress>;

const KEY_ENTER = 13;
const KEY_TAB = 9;
const KEY_ESC = 27;
const SEARCH_RESULTS_LIMIT = 5;
const SEARCH_DEBOUNCE_MS = 120;
const SEARCH_CACHE_TTL_MS = 24 * 60 * 60 * 1000;
const SEARCH_CACHE_MAX_ENTRIES = 75;
const SEARCH_CACHE_PREFIX = "wow-address-search:";
const memorySearchCache = new Map<string, { expiresAt: number; results: SearchAddress[] }>();

export interface SearchAddress {
  housenumber?: string | null;
  streetname: string | null;
  city: string | null;
  state: string | null;
  zip?: string | null;
  pin: string;
}

/** The search worked but found nothing. Any other error means the search itself failed. */
export class AddressNotFoundError extends Error {}

export interface AddressSearchProps {
  onFormSubmit: (searchAddress: SearchAddress, error: any) => void;
  labelText: string | JSX.Element;
  labelClass: string;
  showSubmitButton?: boolean;
  submitButtonText?: string | JSX.Element;
}

type State = {
  isLoading: boolean;
  results: SearchAddress[];
  /** The normalized query that `results` answers; the input may have moved on. */
  resultsFor: string;
};

export function makeEmptySearchAddress(): SearchAddress {
  return {
    housenumber: "",
    streetname: "",
    city: "",
    state: "",
    zip: "",
    pin: "",
  };
}

export function searchAddressToString(sa: SearchAddress): string {
  const prefix = sa.housenumber ? `${sa.housenumber} ` : "";
  const street = sa.streetname || "";
  const city = sa.city ? `, ${sa.city}` : "";
  const state = sa.state ? `, ${sa.state}` : "";
  return `${prefix}${street}${city}${state}`.trim();
}

export function normalizeAddressSearchQuery(query: string): string {
  return query.trim().replace(/\s+/g, " ").toLowerCase();
}

function getCachedSearchResults(query: string): SearchAddress[] | null {
  const cacheKey = normalizeAddressSearchQuery(query);
  const memoryEntry = memorySearchCache.get(cacheKey);
  const now = Date.now();

  if (memoryEntry && memoryEntry.expiresAt > now) {
    return memoryEntry.results;
  }

  if (memoryEntry) {
    memorySearchCache.delete(cacheKey);
  }

  try {
    const rawEntry = window.sessionStorage.getItem(`${SEARCH_CACHE_PREFIX}${cacheKey}`);
    if (!rawEntry) return null;
    const parsedEntry = JSON.parse(rawEntry);
    // Older versions of the app also stored empty results; look those up again.
    const hasResults = Array.isArray(parsedEntry?.results) && parsedEntry.results.length > 0;
    if (!hasResults || parsedEntry.expiresAt <= now) {
      window.sessionStorage.removeItem(`${SEARCH_CACHE_PREFIX}${cacheKey}`);
      return null;
    }
    memorySearchCache.set(cacheKey, parsedEntry);
    return parsedEntry.results;
  } catch {
    return null;
  }
}

function cacheSearchResults(query: string, results: SearchAddress[]) {
  const cacheKey = normalizeAddressSearchQuery(query);
  const entry = {
    expiresAt: Date.now() + SEARCH_CACHE_TTL_MS,
    results,
  };

  memorySearchCache.set(cacheKey, entry);
  if (memorySearchCache.size > SEARCH_CACHE_MAX_ENTRIES) {
    const firstKey = memorySearchCache.keys().next().value;
    memorySearchCache.delete(firstKey);
  }

  try {
    window.sessionStorage.setItem(`${SEARCH_CACHE_PREFIX}${cacheKey}`, JSON.stringify(entry));
  } catch {
    // Best-effort cache only.
  }
}

async function fetchSearchResults(query: string, signal?: AbortSignal): Promise<SearchAddress[]> {
  const baseUrl = process.env.REACT_APP_API_BASE_URL || "";
  const res = await fetch(`${baseUrl}/api/address/search?q=${encodeURIComponent(query)}`, {
    headers: { accept: "application/json" },
    signal,
  });
  if (!res.ok) {
    throw new Error(`Search failed with status ${res.status}`);
  }
  const data = await res.json();
  return (data.result || []).map((row: any) => ({
    pin: row.pin,
    housenumber: row.housenumber,
    streetname: row.streetname,
    city: row.city,
    state: row.state,
    zip: row.zip,
  }));
}

export default class AddressSearch extends React.Component<AddressSearchProps, State> {
  private pendingSearch?: number;
  private activeSearch?: AbortController;
  private isUnmounted = false;
  /** Goes up on every cancel, so a slow submit can tell that it was replaced. */
  private searchVersion = 0;

  constructor(props: AddressSearchProps) {
    super(props);
    this.state = {
      isLoading: false,
      results: [],
      resultsFor: "",
    };
  }

  componentWillUnmount() {
    this.isUnmounted = true;
    if (this.pendingSearch) {
      window.clearTimeout(this.pendingSearch);
    }
    if (this.activeSearch) {
      this.activeSearch.abort();
    }
  }

  /** Cancel any search in progress. Every way of changing the text must call this. */
  clearPendingSearch() {
    this.searchVersion++;
    if (this.pendingSearch) {
      window.clearTimeout(this.pendingSearch);
      this.pendingSearch = undefined;
    }
    if (this.activeSearch) {
      this.activeSearch.abort();
      this.activeSearch = undefined;
    }
  }

  async loadSearchResults(query: string): Promise<SearchAddress[]> {
    const cachedResults = getCachedSearchResults(query);
    if (cachedResults) {
      const limitedResults = cachedResults.slice(0, SEARCH_RESULTS_LIMIT);
      this.setState({
        isLoading: false,
        results: limitedResults,
        resultsFor: normalizeAddressSearchQuery(query),
      });
      return limitedResults;
    }

    const search = new AbortController();
    this.activeSearch = search;
    try {
      const results = await fetchSearchResults(query, search.signal);
      if (this.isUnmounted) {
        return [];
      }
      const limitedResults = results.slice(0, SEARCH_RESULTS_LIMIT);
      this.setState({
        isLoading: false,
        results: limitedResults,
        resultsFor: normalizeAddressSearchQuery(query),
      });
      // Not cached when empty, so that searching again really does look again.
      if (limitedResults.length) cacheSearchResults(query, limitedResults);
      return limitedResults;
    } finally {
      // A newer search may have replaced this one; leave that one cancellable.
      if (this.activeSearch === search) this.activeSearch = undefined;
    }
  }

  handleInputValueChange(value: string) {
    const normalizedValue = value.trim();
    if (!normalizedValue) {
      this.clearPendingSearch();
      this.setState({ isLoading: false, results: [] });
      return;
    }

    this.clearPendingSearch();

    const cachedResults = getCachedSearchResults(normalizedValue);
    if (cachedResults) {
      this.setState({
        isLoading: false,
        results: cachedResults.slice(0, SEARCH_RESULTS_LIMIT),
        resultsFor: normalizeAddressSearchQuery(normalizedValue),
      });
      return;
    }

    this.setState({ isLoading: true });
    this.pendingSearch = window.setTimeout(async () => {
      try {
        await this.loadSearchResults(normalizedValue);
      } catch (e) {
        if (e instanceof DOMException && e.name === "AbortError") {
          return;
        }
        if (this.isUnmounted) {
          return;
        }
        // The user is still typing, so this is not a failed submit. Submitting
        // the form retries the search and reports any error from there.
        this.setState({ isLoading: false, results: [] });
      }
    }, SEARCH_DEBOUNCE_MS);
  }

  /** Suggestions for the text in the box now, not for what it said a moment ago. */
  currentResults(ds: ControllerStateAndHelpers<SearchAddress>): SearchAddress[] {
    const { results, resultsFor } = this.state;
    return resultsFor === normalizeAddressSearchQuery(ds.inputValue || "") ? results : [];
  }

  selectFirstResult(ds: ControllerStateAndHelpers<SearchAddress>): boolean {
    const results = this.currentResults(ds);
    if (results.length === 0) return false;
    const index = ds.highlightedIndex === null ? 0 : ds.highlightedIndex;
    const boundedIndex = Math.max(0, Math.min(index, results.length - 1));
    ds.selectItem(results[boundedIndex]);
    return true;
  }

  handleAutocompleteKeyDown(
    ds: ControllerStateAndHelpers<SearchAddress>,
    event: React.KeyboardEvent
  ) {
    const results = this.currentResults(ds);
    if (event.keyCode === KEY_ENTER) {
      if (this.selectFirstResult(ds)) {
        event.preventDefault();
      }
    }
    if (results.length > 0) {
      if (event.keyCode === KEY_TAB && !event.shiftKey) {
        ds.setHighlightedIndex(
          ds.highlightedIndex === results.length - 1 || ds.highlightedIndex === null
            ? 0
            : ds.highlightedIndex + 1
        );
        event.preventDefault();
      }
      if (event.keyCode === KEY_TAB && event.shiftKey) {
        ds.setHighlightedIndex(
          ds.highlightedIndex === 0 || ds.highlightedIndex === null
            ? results.length - 1
            : ds.highlightedIndex - 1
        );
        event.preventDefault();
      }
    }
    if (event.keyCode === KEY_ESC) {
      this.clearPendingSearch();
      this.setState({
        isLoading: false,
        results: [],
      });
    }
  }

  async handleExplicitSubmit(
    ds: ControllerStateAndHelpers<SearchAddress>,
    event: React.FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    const inputValue = (ds.inputValue || "").trim();
    if (!inputValue) {
      return;
    }

    if (ds.selectedItem && searchAddressToString(ds.selectedItem) === inputValue) {
      this.clearPendingSearch();
      this.setState({ isLoading: false, results: [] });
      this.props.onFormSubmit(ds.selectedItem, null);
      return;
    }

    let results = this.currentResults(ds);
    let index = ds.highlightedIndex === null ? 0 : ds.highlightedIndex;
    if (!results.length) {
      index = 0;
      this.clearPendingSearch();
      const searchVersion = this.searchVersion;
      this.setState({ isLoading: true });
      try {
        results = await this.loadSearchResults(inputValue);
        if (searchVersion !== this.searchVersion) return;
      } catch (e) {
        if (e instanceof DOMException && e.name === "AbortError") {
          return;
        }
        if (searchVersion !== this.searchVersion) return;
        if (!this.isUnmounted) {
          this.setState({ isLoading: false, results: [] });
        }
        this.props.onFormSubmit(makeEmptySearchAddress(), e);
        return;
      }
    }

    if (!results.length) {
      this.props.onFormSubmit(makeEmptySearchAddress(), new AddressNotFoundError());
      return;
    }

    const boundedIndex = Math.max(0, Math.min(index, results.length - 1));
    ds.selectItem(results[boundedIndex]);
  }

  render() {
    return (
      <GeoDownshift
        stateReducer={(state, changes) => {
          switch (changes.type) {
            case Downshift.stateChangeTypes.mouseUp:
            case Downshift.stateChangeTypes.touchEnd:
            case Downshift.stateChangeTypes.blurInput:
              return {
                ...changes,
                inputValue: state.inputValue,
              };

            default:
              return changes;
          }
        }}
        onChange={(sa, downshift) => {
          if (sa) {
            this.clearPendingSearch();
            this.setState({ isLoading: false, results: [] });
            downshift.closeMenu();
            this.props.onFormSubmit(sa, null);
          }
        }}
        itemToString={(sa) => {
          return sa ? searchAddressToString(sa) : "";
        }}
      >
        {(downshift) => {
          const inputOptions: GetInputPropsOptions = {
            onKeyDown: (e) => this.handleAutocompleteKeyDown(downshift, e),
            onChange: (e) => this.handleInputValueChange(e.currentTarget.value),
          };
          const suggestions = this.currentResults(downshift);
          const suggestsClasses = ["geosuggest__suggests"];
          if (!(downshift.isOpen && suggestions.length > 0)) {
            suggestsClasses.push("geosuggest__suggests--hidden");
          }

          return (
            <div className="AddressSearch">
              <form
                className="AddressSearch__form"
                onSubmit={(event) => this.handleExplicitSubmit(downshift, event)}
              >
                <div className="form-group col-xs-12 AddressSearch__inputGroup">
                  <div className="geosuggest">
                    <div className="geosuggest__input-wrapper">
                      <label className={this.props.labelClass} {...downshift.getLabelProps()}>
                        {this.props.labelText}
                      </label>
                      <input
                        autoFocus
                        placeholder="Enter a Chicago address"
                        className="geosuggest__input form-input"
                        {...downshift.getInputProps(inputOptions)}
                      />
                    </div>
                    <div className="geosuggest__suggests-wrapper">
                      <ul className={suggestsClasses.join(" ")} {...downshift.getMenuProps()}>
                        {suggestions.map((item, index) => {
                          const classes = ["geosuggest__item"];
                          if (downshift.highlightedIndex === index) {
                            classes.push("geosuggest__item--active");
                          }
                          const label = searchAddressToString(item);
                          const props = downshift.getItemProps({
                            key: `${item.pin}-${label}`,
                            index,
                            item,
                          });
                          return (
                            <li className={classes.join(" ")} {...props}>
                              <span>{label}</span>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  </div>
                </div>
                {this.props.showSubmitButton && (
                  <button type="submit" className="btn btn-primary AddressSearch__submitButton">
                    {this.props.submitButtonText || "Search"}
                  </button>
                )}
              </form>
            </div>
          );
        }}
      </GeoDownshift>
    );
  }
}
