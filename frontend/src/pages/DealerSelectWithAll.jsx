import { DEALER_REPORT_GROUP_OPTIONS } from "../utils/dealerReportGroups";
import React, { useEffect, useState, useRef } from "react";
import { FaChevronDown } from "react-icons/fa";
import axiosInstance from "../api/axios";
import "./DealerSelect.css";
import { useTranslation } from "react-i18next";

const ALL_DEALERS_VALUE = "__ALL__";

const DealerSelectWithAll = ({
  value,
  onChange,
  allowAll = true,
  placeholder,
  allLabel,
  extraOptions = [],
  showGroupFilter = false,
  unifiedGroupSelection = false,
  dealerPreview = false,
  group = "",
  onGroupChange,
}) => {
  const [dealers, setDealers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [highlightedIndex, setHighlightedIndex] = useState(-1);

  const wrapperRef = useRef(null);
  const searchRef = useRef(null);
  const { t } = useTranslation();

  useEffect(() => {
    const loadDealers = async () => {
      try {
        const res = await axiosInstance.get("/dealer-portal-users/", { params: { ...(showGroupFilter ? { report_groups: 1 } : {}), ...(dealerPreview ? { dealer_preview: 1 } : {}) } });
        setDealers(Array.isArray(res.data) ? res.data : []);
      } catch (e) {
        if (process.env.NODE_ENV === "development") {
          console.error("Error fetching dealers:", e);
        }
        setError(t("dealer_select.error_load"));
      } finally {
        setLoading(false);
      }
    };

    loadDealers();
  }, [t, showGroupFilter, dealerPreview]);

  useEffect(() => {
    if (!open) return;

    const handleClickOutside = (e) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setOpen(false);
        setSearch("");
        setHighlightedIndex(-1);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [open]);

  useEffect(() => {
    if (open) {
      setHighlightedIndex(-1);
      setTimeout(() => searchRef.current?.focus(), 0);
    }
  }, [open]);

  const resolvedAllLabel = allLabel || t("dealer_select.all_dealers");
  const resolvedPlaceholder = placeholder || t("dealer_select.placeholder");

  const groupLabel = (name) => name === "\u0414\u0438\u043b\u0435\u0440\u0430" ? "\u0414\u0438\u043b\u0435\u0440\u0438" : name;
  const options = [
    ...extraOptions,
    ...(showGroupFilter
      ? [...new Set(dealers.map((dealer) => dealer.DealerGroup).filter(Boolean))]
        .sort()
        .map((name) => ({ value: "group:" + name, label: groupLabel(name) }))
      : []),
  ];
  const selectValue = (nextValue) => {
    if (showGroupFilter) {
      const selectedGroup = nextValue.startsWith("group:") ? nextValue.slice(6) : "";
      if (unifiedGroupSelection) {
        onChange(selectedGroup ? DEALER_REPORT_GROUP_OPTIONS.find(option => option.group === selectedGroup)?.value || ALL_DEALERS_VALUE : nextValue);
        return;
      }
      onGroupChange?.(selectedGroup);
      onChange(selectedGroup ? ALL_DEALERS_VALUE : nextValue);
    } else {
      onChange(nextValue);
    }
  };

  const dealerValue = (dealer) => dealerPreview ? dealer.PortalAccountID : dealer.ContractorID;

  const selectedLabel =
    allowAll && value === ALL_DEALERS_VALUE
      ? (showGroupFilter && group ? groupLabel(group) : resolvedAllLabel)
      : options.find((option) => option.value === value)?.label ||
        dealers.find((d) => dealerValue(d) === value)?.ContractorName;

  const filteredExtraOptions = options.filter((option) =>
    option.label?.toLowerCase().includes(search.toLowerCase()),
  );
  const filteredDealers = dealers.filter((d) =>
    d.ContractorName?.toLowerCase().includes(search.toLowerCase()),
  );

  const handleKeyDown = (e) => {
    if (!open) return;

    const totalItems =
      filteredExtraOptions.length +
      filteredDealers.length +
      (allowAll ? 1 : 0);

    if (e.key === "ArrowDown") {
      e.preventDefault();
      setHighlightedIndex((prev) => (prev < totalItems - 1 ? prev + 1 : 0));
    }

    if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlightedIndex((prev) => (prev > 0 ? prev - 1 : totalItems - 1));
    }

    if (e.key === "Enter" && highlightedIndex >= 0) {
      e.preventDefault();

      if (allowAll && highlightedIndex === 0) {
        selectValue(ALL_DEALERS_VALUE);
      } else if (
        filteredExtraOptions[
          highlightedIndex - (allowAll ? 1 : 0)
        ]
      ) {
        selectValue(
          filteredExtraOptions[
            highlightedIndex - (allowAll ? 1 : 0)
          ].value,
        );
      } else {
        const dealerIndex =
          highlightedIndex -
          (allowAll ? 1 : 0) -
          filteredExtraOptions.length;
        const dealer = filteredDealers[dealerIndex];
        if (dealer) selectValue(dealerValue(dealer));
      }

      setOpen(false);
      setSearch("");
      setHighlightedIndex(-1);
    }

    if (e.key === "Escape") {
      setOpen(false);
      setSearch("");
      setHighlightedIndex(-1);
    }
  };

  return (
    <div className="dealer-select" ref={wrapperRef}>
      <div
        className="dealer-select__control"
        onClick={() => setOpen((o) => !o)}
      >
        <span className={selectedLabel ? "" : "placeholder"}>
          {selectedLabel || resolvedPlaceholder}
        </span>
        <FaChevronDown className="arrow" size={12} />
      </div>

      {open && (
        <div className="dealer-select__dropdown" onKeyDown={handleKeyDown}>
          <input
            ref={searchRef}
            type="text"
            placeholder={t("dealer_select.search_placeholder")}
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setHighlightedIndex(allowAll ? 0 : -1);
            }}
            className="dealer-select__search"
          />

          <div className="dealer-select__list">
            {loading && (
              <div className="dealer-select__empty">{t("dealer_select.loading")}</div>
            )}

            {!loading && error && (
              <div className="dealer-select__empty error">{error}</div>
            )}

            {!loading && !error && (
              <>
                {allowAll && (
                  <div
                    className={`dealer-select__option all-dealers ${
                      highlightedIndex === 0 ? "active" : ""
                    }`}
                    onMouseEnter={() => setHighlightedIndex(0)}
                    onClick={() => {
                      selectValue(ALL_DEALERS_VALUE);
                      setOpen(false);
                      setSearch("");
                      setHighlightedIndex(-1);
                    }}
                  >
                    <strong>{resolvedAllLabel}</strong>
                  </div>
                )}

                {filteredExtraOptions.map((option, idx) => (
                  <div
                    key={option.value}
                    className={`dealer-select__option ${
                      highlightedIndex === idx + (allowAll ? 1 : 0)
                        ? "active"
                        : ""
                    }`}
                    onMouseEnter={() =>
                      setHighlightedIndex(idx + (allowAll ? 1 : 0))
                    }
                    onClick={() => {
                      selectValue(option.value);
                      setOpen(false);
                      setSearch("");
                      setHighlightedIndex(-1);
                    }}
                  >
                    <strong>{option.label}</strong>
                  </div>
                ))}

                {filteredExtraOptions.length === 0 &&
                filteredDealers.length === 0 ? (
                  <div className="dealer-select__empty">{t("dealer_select.empty")}</div>
                ) : (
                  filteredDealers.map((d, idx) => (
                    <div
                      key={dealerValue(d)}
                      className={`dealer-select__option ${
                        highlightedIndex ===
                        idx +
                          (allowAll ? 1 : 0) +
                          filteredExtraOptions.length
                          ? "active"
                          : ""
                      }`}
                      onMouseEnter={() =>
                        setHighlightedIndex(
                          idx +
                            (allowAll ? 1 : 0) +
                            filteredExtraOptions.length,
                        )
                      }
                      onClick={() => {
                        selectValue(dealerValue(d));
                        setOpen(false);
                        setSearch("");
                        setHighlightedIndex(-1);
                      }}
                    >
                      {d.ContractorName}
                    </div>
                  ))
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default DealerSelectWithAll;
