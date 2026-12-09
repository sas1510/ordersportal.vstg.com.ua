import { zkzDuplicateWarning } from "../../utils/zkzDuplicateWarning";
import { useModalDraft } from "../../hooks/useModalDraft";
import { modalDraftKey, modalDrafts } from "../../utils/modalDrafts";
import { extractAddressCoordinates } from "../../utils/addressCoordinates";
import { normalizeDeliveryAddressText, restoreCalculationAddress } from "../../utils/calculationDeliveryAddress";
import React, { useState, useEffect, useCallback, useRef } from "react";
import axiosInstance from "../../api/axios.js";
import { useNotification } from "../../hooks/useNotification";
import "./NewCalculationModal.css";
import DealerSelect from "../../pages/DealerSelect";
import { useTranslation } from "react-i18next";
import {
  FaTimes,
  FaSave,
  FaUpload,
  FaTrash,
  FaArrowUp,
  FaUserAlt,
  FaChevronDown,
  FaCamera, // Додали іконку для фотографій
} from "react-icons/fa";

import ClientAddressModal from "./ClientAddressModal";
import { useAuthGetRole } from "../../hooks/useAuthGetRole";

const CALCULATION_NUMBER_MAX_LENGTH = 14;
const PHOTO_UPLOAD_QUALITY = 0.92;

const NewCalculationModal = ({
  isOpen,
  onClose,
  onSave,
  initialCalculation = null,
}) => {
  const { addNotification } = useNotification();
  const { t, i18n } = useTranslation();
  const isEditMode = Boolean(initialCalculation?.id);
  const [orderNumber, setOrderNumber] = useState("");
  const [file, setFile] = useState(null);
  const [duplicateCheck, setDuplicateCheck] = useState({});
  const [fileName, setFileName] = useState(t("orders.newOrderModal.error_message_2"));
  const [itemsCount, setItemsCount] = useState(1);
  const [comment, setComment] = useState("");
  const [_submitError, setSubmitError] = useState(null);
  const [dealerId, setDealerId] = useState("");
  const [addresses, setAddresses] = useState([]);
  const [addressGuid, setAddressGuid] = useState("");
  const [addressesLoading, setAddressesLoading] = useState(false);
  const [addressesLoaded, setAddressesLoaded] = useState(false);
  const [isAddressOpen, setIsAddressOpen] = useState(false);

  const [loading, setLoading] = useState(false);
  const submitInFlightRef = useRef(false);
  const idempotencyKeyRef = useRef(null);

  const [addressMode, setAddressMode] = useState("dealer"); // dealer | client | pickup

  const [dealerCoords, setDealerCoords] = useState(null); // { lat, lng }

  const [customAddress, setCustomAddress] = useState({
    text: "",
    lat: null,
    lng: null,
  });

  const [isClientAddressModalOpen, setIsClientAddressModalOpen] =
    useState(false);
  const [orderNumberTouched, setOrderNumberTouched] = useState(false);
  const [itemsCountTouched, setItemsCountTouched] = useState(false);
  const [commentTouched, setCommentTouched] = useState(false);
  const [addressTouched, updateAddressTouched] = useState(false);
  const addressTouchedRef = useRef(false);
  const setAddressTouched = (touched) => {
    addressTouchedRef.current = touched;
    updateAddressTouched(touched);
  };
  const [fileTouched, setFileTouched] = useState(false);
  const [photosTouched, setPhotosTouched] = useState(false);

  // 📸 Стейт для зберігання масиву обраних фотографій
  const [photos, setPhotos] = useState([]);

  const { isBackoffice, isDealer, user: draftUser } = useAuthGetRole();
  const isManager = isBackoffice;
  const restoredAddressRef = useRef(null);
  const addressRequestRef = useRef(0);
  const draftKey = modalDraftKey(draftUser, "calculation", initialCalculation?.id || "new");
  const resolvedLanguage = (i18n.resolvedLanguage || i18n.language || "uk")
    .toLowerCase()
    .split("-")[0];

  useEffect(() => {
    if (!isOpen) return;

    // A newly opened form is a new create operation. Retries within the
    // same open form continue using this key until a definite conflict.
    idempotencyKeyRef.current = null;

    setOrderNumber(
      String(
        initialCalculation?.webNumber ||
          initialCalculation?.number ||
          "",
      ).slice(0, CALCULATION_NUMBER_MAX_LENGTH),
    );
    setFile(null);
    setFileName(
      initialCalculation?.fileName ||
        t("orders.newOrderModal.error_message_2"),
    );
    setItemsCount(
      initialCalculation?.constructionsCount ??
        initialCalculation?.constructionsQTY ??
        1,
    );
    setComment(initialCalculation?.sourceComment || "");
    setDealerId(initialCalculation?.dealerId || "");
    setAddresses([]);
    setAddressGuid("");
    setDealerCoords(null);
    setIsAddressOpen(false);
    const savedAddress = restoreCalculationAddress(initialCalculation);
    const hasClientContact = savedAddress.text && savedAddress.fullName && savedAddress.phone;
    setAddressMode(savedAddress.isPickup ? "pickup" : hasClientContact ? "client" : "dealer");
    setCustomAddress(savedAddress);
    restoredAddressRef.current = null;
    setPhotos([]);
    setOrderNumberTouched(false);
    setItemsCountTouched(false);
    setCommentTouched(false);
    setAddressTouched(false);
    setFileTouched(false);
    setPhotosTouched(false);
    setSubmitError(null);
  }, [isOpen, draftKey]);

  const {ready: draftReady, error: draftError, persist: persistDraft, clear: clearDraft} = useModalDraft({
    key: draftKey, open: isOpen,
    value: {orderNumber, file, fileName, itemsCount, comment, dealerId, addressGuid, dealerCoords, addressMode, customAddress, photos, idempotencyKey:idempotencyKeyRef.current,
      orderNumberTouched, itemsCountTouched, commentTouched, addressTouched, fileTouched, photosTouched},
    hasContent: Boolean(orderNumber || file || comment || photos.length || dealerId || addressTouched || itemsCount !== 1),
    onRestore: saved => {
      idempotencyKeyRef.current = saved.idempotencyKey || null;
      setOrderNumber(saved.orderNumber || ""); setFile(saved.file || null); setFileName(saved.fileName || t("orders.newOrderModal.error_message_2"));
      setItemsCount(saved.itemsCount ?? 1); setComment(saved.comment || ""); setDealerId(saved.dealerId || "");
      if (saved.addressTouched || !isEditMode) {
        restoredAddressRef.current = saved.addressGuid || null;
        setAddressGuid(saved.addressGuid || "");
        setDealerCoords(saved.dealerCoords || null);
        setAddressMode(saved.addressMode || "dealer");
        setCustomAddress(saved.customAddress || {text:"",lat:null,lng:null});
      }
      setPhotos(saved.photos || []);
      setOrderNumberTouched(!!saved.orderNumberTouched); setItemsCountTouched(!!saved.itemsCountTouched); setCommentTouched(!!saved.commentTouched);
      setAddressTouched(!!saved.addressTouched); setFileTouched(!!saved.fileTouched); setPhotosTouched(!!saved.photosTouched);
    },
  });

  const extractCoordinates = extractAddressCoordinates;

  const checkAddressCoordinates = (addressObj) => {
    const coords = extractCoordinates(addressObj);
    if (!coords) {
      addNotification(
        <div style={{ lineHeight: "1.4" }}>
          <strong>{t("orders.newOrderModal.coord_message_1")}</strong> <br />
          {t("orders.newOrderModal.coord_message_2")}{" "}
          <br />
          {t("orders.newOrderModal.coord_message_3")}
        </div>,
        "warning",
        10000,
      );
    }
    return coords;
  };

  const translateAddressesForLanguage = useCallback(
    async (items = []) => {
      if (resolvedLanguage === "uk") {
        return items;
      }

      return Promise.all(
        items.map(async (item) => {
          try {
            const response = await fetch(
              `https://api.mymemory.translated.net/get?q=${encodeURIComponent(item.AddressValue || "")}&langpair=uk|${resolvedLanguage}`,
            );
            const data = await response.json();
            const translatedText = data?.responseData?.translatedText?.trim();

            return {
              ...item,
              AddressValue: translatedText || item.AddressValue,
            };
          } catch {
            return item;
          }
        }),
      );
    },
    [resolvedLanguage],
  );

  const loadAddresses = async (contractorGuid = null) => {
    const requestId = ++addressRequestRef.current;
    const useSavedAddress = isEditMode && (!contractorGuid || contractorGuid === initialCalculation?.dealerId);
    const savedAddress = restoreCalculationAddress(useSavedAddress ? initialCalculation : null);
    setAddressesLoading(true);
    setAddressesLoaded(false);
    setAddresses([]);
    setAddressGuid("");
    setDealerCoords(null);

    try {
      const res = await axiosInstance.get("/dealer-addresses/", {
        params: contractorGuid ? { contractor: contractorGuid } : {},
      });

      const list = res.data?.addresses || [];
      const deliveryAddresses = list.filter(
        (a) =>
          a.IsDefault === true ||
          a.IsDefault === 1 ||
          a.IsDefault === "\u0001" ||
          (typeof a.AddressKind === "string" &&
            a.AddressKind.toLowerCase().includes("достав")),
      );

      const translatedAddresses =
        await translateAddressesForLanguage(deliveryAddresses);
      if (requestId !== addressRequestRef.current) return;

      setAddresses(translatedAddresses);
      setAddressesLoaded(true);

      const selectedSourceAddressText = normalizeDeliveryAddressText(savedAddress.text);
      const initialAddressIndex = deliveryAddresses.findIndex(
        (address) => selectedSourceAddressText
          && normalizeDeliveryAddressText(address?.AddressValue) === selectedSourceAddressText,
      );

      const initialAddressByGuid = translatedAddresses.find(
        (address) =>
          useSavedAddress && Boolean(initialCalculation?.deliveryAddressGuid)
          && address.AddressKindGUID ===
          initialCalculation?.deliveryAddressGuid,
      );

      const initialAddressByText =
        initialAddressIndex >= 0
          ? translatedAddresses[initialAddressIndex]
          : null;

      const def = translatedAddresses.find(
        (a) =>
          a.IsDefault === "\u0001" || a.IsDefault === 1 || a.IsDefault === true,
      );

      const restoredAddress = translatedAddresses.find(address => address.AddressKindGUID === restoredAddressRef.current);
      if (useSavedAddress && !addressTouchedRef.current) {
        if (savedAddress.isPickup) {
          setAddressMode("pickup");
          return;
        }
        if (savedAddress.text && !initialAddressByGuid && !initialAddressByText) {
          setAddressMode("client");
          setCustomAddress(savedAddress);
          return;
        }
        setAddressMode("dealer");
        setCustomAddress({ text: "", lat: null, lng: null });
      }
      const preselectedAddress =
        (addressTouchedRef.current ? restoredAddress : null) || initialAddressByGuid ||
        initialAddressByText ||
        def ||
        (translatedAddresses.length === 1 ? translatedAddresses[0] : null);

      if (preselectedAddress) {
        restoredAddressRef.current = null;
        setAddressGuid(preselectedAddress.AddressKindGUID);
        const coords = checkAddressCoordinates(preselectedAddress);
        setDealerCoords(coords);
      }
    } catch (err) {
      if (requestId !== addressRequestRef.current) return;
      console.error(err);
      addNotification(
        <div className="flex ai-center jc-space-between gap-5" style={{ minWidth: "250px" }}>
          <span>{t("orders.newOrderModal.error_message_1")}</span>
          <button
            onClick={() => loadAddresses(contractorGuid)}
            style={{
              background: "white",
              color: "#d32f2f",
              border: "none",
              borderRadius: "4px",
              padding: "4px 4px",
              marginRight: "8px",
              cursor: "pointer",
              fontSize: "12px",
              fontWeight: "bold",
              whiteSpace: "nowrap",
            }}
          >
            {t("orders.newOrderModal.repeat")}
          </button>
        </div>,
        "error",
        0,
      );
    } finally {
      if (requestId === addressRequestRef.current) setAddressesLoading(false);
    }
  };

  useEffect(() => {
    const handleEsc = (event) => {
      if (event.key === "Escape" && !isClientAddressModalOpen) onClose();
    };
    if (isOpen) window.addEventListener("keydown", handleEsc);
    return () => window.removeEventListener("keydown", handleEsc);
  }, [isOpen, onClose, isClientAddressModalOpen]);

  useEffect(() => {
    if (!isOpen || !draftReady) return;
    if (isManager) {
      if (dealerId) loadAddresses(dealerId);
    } else {
      loadAddresses();
    }
    return () => { addressRequestRef.current += 1; };
  }, [isOpen, dealerId, isManager, resolvedLanguage, draftReady]);

  const handleAddressSelect = (addr) => {
    setAddressGuid(addr.AddressKindGUID);
    setIsAddressOpen(false);
    const coords = checkAddressCoordinates(addr);
    setDealerCoords(coords);
    setAddressTouched(true);
  };

  const isDealerAddressDefault = (guid) => addresses.find((address) => address.AddressKindGUID === guid)?.IsDefault !== false;

  useEffect(() => {
    setDuplicateCheck({});
    if (!isOpen || isEditMode || !draftReady || !file?.name?.toLowerCase().endsWith(".zkz") || (isManager && !dealerId)) return;
    const controller = new AbortController();
    setDuplicateCheck({ loading: true });
    axiosInstance.post("/calculations/check-zkz-duplicates/", {
      file_name: file.name, file_size: file.size, ...(isManager ? { contractor_guid: dealerId } : {}),
    }, { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setDuplicateCheck(data);
    }).catch(() => {
      if (!controller.signal.aborted) setDuplicateCheck({ error: "Не вдалося перевірити файл. Перевірку буде повторено перед створенням." });
    });
    return () => controller.abort();
  }, [isOpen, isEditMode, draftReady, file, isManager, dealerId]);

  const handleFileChange = (e) => {
    const selected = e.target.files[0];
    setFile(selected);
    setFileTouched(Boolean(selected));
    setFileName(
      selected
        ? selected.name
        : initialCalculation?.fileName ||
            t("orders.newOrderModal.error_message_2"),
    );
  };

  const handleClearFile = () => {
    setFile(null);
    setFileTouched(false);
    setFileName(
      initialCalculation?.fileName ||
        t("orders.newOrderModal.error_message_2"),
    );
    const input = document.getElementById("new-calc-file");
    if (input) input.value = "";
  };

  // 📸 Хендлер вибору фотографій (дозволяє додавати декілька)
  const handlePhotosChange = (e) => {
    const selectedFiles = Array.from(e.target.files);
    // Додаємо нові файли до вже існуючих у стейті
    setPhotos((prevPhotos) => [...prevPhotos, ...selectedFiles]);
    if (selectedFiles.length > 0) {
      setPhotosTouched(true);
    }
  };

  // 📸 Хендлер видалення окремого фото з масиву
  const handleRemovePhoto = (indexToRemove) => {
    setPhotos((prevPhotos) => prevPhotos.filter((_, index) => index !== indexToRemove));
  };

  const resetForm = () => {
    setOrderNumber("");
    setFile(null);
    setFileName(t("orders.newOrderModal.error_message_2"));
    setItemsCount(1);
    setComment("");
    setDealerId("");
    setAddresses([]);
    setAddressGuid("");
    setDealerCoords(null);
    setIsAddressOpen(false);
    setAddressMode("dealer");
    setCustomAddress({ text: "", lat: null, lng: null });
    setPhotos([]); // Очищуємо фото
    setOrderNumberTouched(false);
    setItemsCountTouched(false);
    setCommentTouched(false);
    setAddressTouched(false);
    setFileTouched(false);
    setPhotosTouched(false);
  };

  const handleCloseWithReset = () => {
    persistDraft();
    resetForm();
    onClose();
  };
  const discardDraft = () => {
    clearDraft();
    if (draftKey) modalDrafts.remove(draftKey + ":client-address").catch(() => {});
    resetForm();
    onClose();
  };

  // Хелпер для конвертації файлу в Base64 string
  const fileToBase64 = (fileObject) => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = reject;
      reader.readAsDataURL(fileObject);
    });
  };

  const sanitizeUploadBaseName = (rawName, fallback = "photo") => {
    const baseName = String(rawName || "")
      .replace(/\.[^.]+$/, "")
      .normalize("NFKD")
      .replace(/[^\w\s-]/g, "")
      .trim()
      .replace(/[\s-]+/g, "_");

    return baseName || fallback;
  };

  const imageFileToJpegBase64 = (fileObject) => {
    return new Promise((resolve, reject) => {
      const objectUrl = URL.createObjectURL(fileObject);
      const img = new Image();

      img.onload = () => {
        try {
          const canvas = document.createElement("canvas");
          canvas.width = img.naturalWidth || img.width;
          canvas.height = img.naturalHeight || img.height;

          const ctx = canvas.getContext("2d");
          if (!ctx) {
            throw new Error("Canvas 2D context unavailable");
          }

          ctx.drawImage(img, 0, 0);
          const dataUrl = canvas.toDataURL("image/jpeg", PHOTO_UPLOAD_QUALITY);
          URL.revokeObjectURL(objectUrl);
          resolve(dataUrl.split(",")[1]);
        } catch (error) {
          URL.revokeObjectURL(objectUrl);
          reject(error);
        }
      };

      img.onerror = (error) => {
        URL.revokeObjectURL(objectUrl);
        reject(error);
      };

      img.src = objectUrl;
    });
  };

  const normalizePhotoForUpload = async (photoFile, index) => {
    const safeBaseName = sanitizeUploadBaseName(
      photoFile?.name,
      `photo_${Date.now()}_${index + 1}`,
    );

    try {
      const fileDataB64 = await imageFileToJpegBase64(photoFile);
      return {
        fileName: `${safeBaseName}.jpg`,
        fileDataB64,
      };
    } catch (error) {
      console.warn("Photo normalization failed, using original file", error);
      const fileDataB64 = await fileToBase64(photoFile);
      const originalExt =
        photoFile?.name?.split(".").pop()?.trim().toLowerCase() || "jpg";

      return {
        fileName: `${safeBaseName}.${originalExt}`,
        fileDataB64,
      };
    }
  };

  const handleSubmit = async (e) => {
    e?.preventDefault();
    if (submitInFlightRef.current) return;
    setSubmitError(null);

    if ((!file && !isEditMode) || !itemsCount) {
      addNotification(t("orders.newOrderModal.error_message_3"), "error");
      return;
    }

    if ((!isEditMode || addressTouched) && addressMode === "dealer" && !addressGuid) {
      addNotification(t("orders.newOrderModal.error_message_4"), "error");
      return;
    }

    if ((!isEditMode || addressTouched) && addressMode === "client" && !customAddress.text) {
      addNotification(t("orders.newOrderModal.error_message_5"), "error");
      return;
    }

    submitInFlightRef.current = true;
    setLoading(true);

    try {
      let duplicateConfirmed = false;
      if (!isEditMode && file?.name?.toLowerCase().endsWith(".zkz")) {
        const { data: check } = await axiosInstance.post("/calculations/check-zkz-duplicates/", {
          file_name: file.name, file_size: file.size, ...(isManager ? { contractor_guid: dealerId } : {}),
        });
        setDuplicateCheck(check);
        if (check.matches?.length || check.unchecked?.length) {
          if (!window.confirm(zkzDuplicateWarning(check) + "\n\nУсе одно створити повторну заявку?")) return;
          duplicateConfirmed = true;
        }
      }
      // 1. Конвертуємо основний файл розрахунку
      const mainFileBase64 = file
        ? await fileToBase64(file)
        : null;

      // 2. Асинхронно конвертуємо весь масив фотографій у формат [{ fileName, fileDataB64 }, ...]
      const convertedPhotos = await Promise.all(
        photos.map((photoFile, index) => normalizePhotoForUpload(photoFile, index))
      );

      const normalizedOrderNumber = String(orderNumber || "").slice(
        0,
        CALCULATION_NUMBER_MAX_LENGTH,
      );

      // 3. Формуємо фінальний JSON payload
      const payload = isEditMode
        ? {
            ...(isManager && dealerId && { contractor_guid: dealerId }),
            ...(orderNumberTouched && {
              order_number: normalizedOrderNumber,
            }),
            ...(itemsCountTouched && {
              items_count: Number(itemsCount),
            }),
            ...(commentTouched && {
              comment,
            }),
            ...(photosTouched && convertedPhotos.length > 0 && {
              photos: convertedPhotos,
            }),
            ...(addressTouched &&
              (addressMode === "dealer"
                ? {
                    delivery_address_guid: addressGuid,
                    delivery_address_is_default: isDealerAddressDefault(addressGuid),
                    ...(dealerCoords && {
                      delivery_address_coordinates: dealerCoords,
                    }),
                  }
                : addressMode === "pickup"
                  ? { delivery_is_pickup: true }
                  : addressMode === "client"
                    ? {
                      client_address: {
                        text: customAddress.text,
                        lat: customAddress.lat,
                        lng: customAddress.lng,
                        region: customAddress.region,
                        district: customAddress.district,
                        city: customAddress.city,
                        street: customAddress.street,
                        house: customAddress.house,
                        apartment: customAddress.apartment,
                        entrance: customAddress.entrance,
                        floor: customAddress.floor,
                        note: customAddress.note,
                        full_name: customAddress.fullName,
                        phone: customAddress.phone,
                        extra_info: customAddress.extraInfo,
                        wants_crane_delivery: customAddress.wantsCraneDelivery === true,
                        contractor_guid: customAddress.contractor_guid || dealerId || null,
                      },
                    }
                    : {})),
          }
        : {
            ...(isManager && dealerId && { contractor_guid: dealerId }),
            order_number: normalizedOrderNumber,
            items_count: Number(itemsCount),
            comment,
            photos: convertedPhotos,
            ...(addressMode === "dealer"
              ? {
                  delivery_address_guid: addressGuid,
                    delivery_address_is_default: isDealerAddressDefault(addressGuid),
                  ...(dealerCoords && {
                    delivery_address_coordinates: dealerCoords,
                  }),
                }
              : addressMode === "pickup"
                ? { delivery_is_pickup: true }
                : addressMode === "client"
                  ? {
                    client_address: {
                      text: customAddress.text,
                      lat: customAddress.lat,
                      lng: customAddress.lng,
                      region: customAddress.region,
                      district: customAddress.district,
                      city: customAddress.city,
                      street: customAddress.street,
                      house: customAddress.house,
                      apartment: customAddress.apartment,
                      entrance: customAddress.entrance,
                      floor: customAddress.floor,
                      note: customAddress.note,
                      full_name: customAddress.fullName,
                      phone: customAddress.phone,
                      extra_info: customAddress.extraInfo,
                      wants_crane_delivery: customAddress.wantsCraneDelivery === true,
                      contractor_guid: customAddress.contractor_guid || dealerId || null,
                    },
                  }
                  : {}),
          };

      if (file && mainFileBase64) {
        payload.file = {
          fileName: file.name,
          fileDataB64: mainFileBase64,
        };
      }

      if (duplicateConfirmed) payload.duplicate_zkz_confirmed = true;

      const endpoint = isEditMode
        ? `/calculations/${initialCalculation.id}/update/`
        : "/calculations/create/";

      if (!isEditMode && !idempotencyKeyRef.current) {
        idempotencyKeyRef.current = window.crypto?.randomUUID?.() || (Date.now().toString() + "-" + Math.random().toString());
      }
      await persistDraft({idempotencyKey:idempotencyKeyRef.current});
      const response = await axiosInstance.post(
        endpoint,
        payload,
        !isEditMode ? { headers: { "Idempotency-Key": idempotencyKeyRef.current } } : undefined,
      );

      if (response.data?.success === false) {
        throw new Error(
          response.data?.error ||
            "1C returned an update error",
        );
      }

      addNotification(
        isEditMode
          ? t("orders.newOrderModal.order_updated", { orderNumber: orderNumber || initialCalculation?.number || "" })
          : t("orders.newOrderModal.order_created", { orderNumber: orderNumber }),
        "success",
      );
      clearDraft();
      if (draftKey) modalDrafts.remove(draftKey + ":client-address").catch(() => {});
      onSave?.(response.data);
      resetForm();
      onClose();
    } catch (error) {
      if (error.response?.data?.code === "duplicate_zkz") {
        setDuplicateCheck(error.response.data);
        addNotification("Знайдено можливу повторну заявку. Перевірте попередження біля файлу.", "warning");
        return;
      }
      console.error(error);

      addNotification(
        <div className="flex ai-center jc-space-between gap-5" style={{ minWidth: "250px" }}>
          <div className="column">
            <strong>
              {isEditMode
                ? t("orders.newOrderModal.error_message_8")
                : t("orders.newOrderModal.error_message_6")}
            </strong>
            {isEditMode && error?.message ? (
              <span style={{ marginTop: "4px", fontSize: "12px" }}>
                {error.message}
              </span>
            ) : null}
          </div>
          <button
            onClick={handleSubmit}
            style={{
              background: "white",
              color: "#d32f2f",
              border: "none",
              borderRadius: "4px",
              padding: "5px 10px",
              marginRight: "7px",
              cursor: "pointer",
              fontSize: "11px",
              fontWeight: "bold",
              boxShadow: "0 2px 4px rgba(0,0,0,0.1)",
            }}
          >
            {t("orders.newOrderModal.repeat")}
          </button>
        </div>,
        "error",
        10000,
      );
    } finally {
      submitInFlightRef.current = false;
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <>
      <div className="new-calc-modal-overlay" onClick={(event) => event.stopPropagation()}>
        <div className="new-calc-modal-window" onClick={(e) => e.stopPropagation()}>
          {draftError && <p role="alert" className="warning">Не вдалося зберегти чернетку в браузері. Не оновлюйте сторінку до збереження.</p>}
          <div className="new-calc-modal-border-top">
            <div className="new-calc-modal-header">
              <span className="icon icon-calculator" />
              <h3>
                {isEditMode
                  ? t("orders.newOrderModal.order_edit")
                  : t("orders.newOrderModal.order_create")}
              </h3>
              <span className="icon icon-cross new-calc-close-btn" onClick={handleCloseWithReset} />
            </div>
          </div>

          <div className="new-calc-modal-body" style={{visibility:draftReady ? "visible" : "hidden"}}>
            <form className="new-calc-form" onSubmit={handleSubmit}>
             <label className="new-calc-label">
                <div className="new-calc-label-row new-calc-label-row--order-number">
  <span className="new-calc-field-title">
    {t("orders.newOrderModal.order_number_label")}
  </span>

  <input
    type="text"
    value={orderNumber}
    onChange={(e) => {
      setOrderNumber(
        e.target.value.slice(0, CALCULATION_NUMBER_MAX_LENGTH),
      );
      setOrderNumberTouched(true);
    }}
    maxLength={CALCULATION_NUMBER_MAX_LENGTH}
    className="new-calc-input"
    placeholder={t("orders.newOrderModal.order_number_placeholder")}
  />
</div>

                <small className="new-calc-field-hint">
                  {t("orders.newOrderModal.order_number_hint")}
                </small>
              </label>

              {isManager && (
                <div className="new-calc-label-row">
                  <span className="flex items-center gap-2">
                    <FaUserAlt />
                    <span>{t("orders.newOrderModal.dealer")}</span>
                  </span>
                  <DealerSelect value={dealerId} onChange={setDealerId} />
                </div>
              )}
              
              <div className="address-mode-switch">
                <label>
                  <input
                    type="radio"
                    checked={addressMode === "dealer"}
                    onChange={() => {
                      setAddressMode("dealer");
                      setAddressTouched(true);
                    }}
                  />
                  {t("orders.newOrderModal.myAddress")}
                </label>
                <label>
                  <input
                    type="radio"
                    checked={addressMode === "client"}
                    onChange={() => {
                      setAddressMode("client");
                      setAddressTouched(true);
                    }}
                  />
                  {t("orders.newOrderModal.clientAddress")}
                </label>
                {addressMode === "client" && (
                  <div className="client-address-crane-row">
                <label className="client-address-crane-option">
                  <input
                    type="checkbox"
                    checked={customAddress.wantsCraneDelivery === true}
                    onChange={(event) => {
                      const checked = event.target.checked;
                      setCustomAddress((current) => ({ ...current, wantsCraneDelivery: checked }));
                      setAddressTouched(true);
                    }}
                  />
                  Хочу доставку Кран-Маніпулятором.
                </label>
                  <section className="crane-terms-inline">
                    <h2>Умови доставки краном-маніпулятором</h2>
                    <p>Послуга надається <strong className="crane-terms-emphasis">АВТОМАТИЧНО</strong>, коли:</p>
                    <ol>
                      <li>Замовлено будь-яку Розсувну Систему.</li>
                      <li>Замовлено будь-яку Розсувну Систему та інші типи конструкцій у Зв’язці на одну адресу доставки.</li>
                      <li>Замовлено 10 або більше конструкцій будь-якого типу в одному замовленні або у зв’язці на одну адресу доставки.</li>
                    </ol>
                    <p>В інших випадках послуга надається за погодженням із Вашим регіональним менеджером.</p>
                    <p className="crane-terms-warning"><strong className="crane-terms-emphasis">Важливо:</strong> усі конструкції доставляються в <strong className="crane-terms-emphasis">ДЕРЕВ’ЯНИХ ПАЛЕТАХ</strong>.</p>
                  </section>
                  </div>
                )}
                <label>
                  <input
                    type="radio"
                    checked={addressMode === "pickup"}
                    onChange={() => {
                      setAddressMode("pickup");
                      setAddressTouched(true);
                    }}
                  />
                  {t("orders.newOrderModal.pickup", "Самовивіз")}
                </label>
              </div>

              {addressMode === "dealer" && (
                <div className="new-calc-label-row address-dropdown-wrapper">
                  <span>{t("orders.newOrderModal.address")}</span>
                  <div
                    className={`address-dropdown ${isAddressOpen ? "open" : ""}`}
                    onClick={() => !addressesLoading && addresses.length > 0 && setIsAddressOpen((p) => !p)}
                  >
                    <div className="address-dropdown-selected">
                      <span>
                        {addressesLoading
                          ? t("orders.newOrderModal.loadingOfAddress")
                          : addressesLoaded && addresses.length === 0
                            ? t("orders.newOrderModal.noDealerAddresses", "Немає збережених адрес доставки")
                            : addresses.find((a) => a.AddressKindGUID === addressGuid)?.AddressValue || t("orders.newOrderModal.error_message_4")}
                      </span>
                      <FaChevronDown className={`dropdown-arrow-icon ${isAddressOpen ? "rotated" : ""}`} />
                    </div>

                    {isAddressOpen && addresses.length > 0 && (
                      <div className="address-dropdown-menu">
                        {addresses.map((a) => (
                          <div
                            key={a.AddressKindGUID}
                            className="address-dropdown-item"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleAddressSelect(a);
                            }}
                          >
                            {a.AddressValue}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {addressMode === "dealer" && addressesLoaded && addresses.length === 0 && (
                <p role="status" className="new-calc-field-hint">
                  {t("orders.newOrderModal.enterAddressOrPickup", "Вкажіть адресу клієнта вручну або оберіть самовивіз.")}
                </p>
              )}

              {addressMode === "client" && (
                <div className="client-address-block">
                  <label className="new-calc-label">
                    <span>{t("orders.newOrderModal.clientAddress")}</span>
                    <div style={{ display: "flex", gap: "8px" }}>
                      <input
                        className="new-calc-input"
                        readOnly
                        value={customAddress.text || ""}
                        placeholder={t("orders.newOrderModal.error_message_7")}
                        onClick={() => setIsClientAddressModalOpen(true)}
                      />
                      <button
                        type="button"
                        className="new-calc-btn-save"
                        style={{ padding: "0 15px", whiteSpace: "nowrap" }}
                        onClick={() => setIsClientAddressModalOpen(true)}
                      >
                        {t("orders.newOrderModal.choose")}
                      </button>
                    </div>
                    <span className="client-address-manager-note">
                      {t("orders.newOrderModal.client_address_manager_note")}
                    </span>
                  </label>
                </div>
              )}

     
              <div className="new-calc-top-upload-row">
                <div
                  className="new-calc-file-upload new-calc-file-upload--compact"
                  role="button"
                  tabIndex={0}
                  onClick={(event) => {
                    if (!event.target.closest(".new-calc-clear-file")) {
                      document.getElementById("new-calc-file")?.click();
                    }
                  }}
                  onKeyDown={(event) => {
                    if (event.target === event.currentTarget && (event.key === "Enter" || event.key === " ")) {
                      event.preventDefault();
                      document.getElementById("new-calc-file")?.click();
                    }
                  }}
                >
                  <label
                    htmlFor="new-calc-file"
                    className="new-calc-upload-label"
                    onClick={(event) => event.stopPropagation()}
                  >
                    <FaUpload size={20} />
                    <span>{t("orders.newOrderModal.downloadZKZ")}</span>
                    <input
                      type="file"
                      id="new-calc-file"
                      // accept=".zkz"
                      onChange={handleFileChange}
                      hidden
                    />
                  </label>
                  <div className="new-calc-file-name">
                    <span className="new-calc-file-name-text" title={fileName}>{fileName}</span>
                    {!isEditMode && file?.name && /\.zkz$/i.test(file.name) && (
                      <button
                        type="button"
                        className="new-calc-use-file-number"
                        aria-label={t("orders.newOrderModal.use_zkz_name", "Взяти номер із ZKZ")}
                        title={t("orders.newOrderModal.use_zkz_name", "Взяти номер із ZKZ")}
                        onClick={(event) => {
                          event.stopPropagation();
                          if (orderNumber.trim()) {
                            addNotification("Номер замовлення вже заповнено.", "warning");
                            return;
                          }
                          const fileNumber = file.name.replace(/\.zkz$/i, "").trim().slice(0, CALCULATION_NUMBER_MAX_LENGTH);
                          if (!fileNumber) {
                            addNotification("У назві файлу ZKZ немає номера для підстановки.", "warning");
                            return;
                          }
                          setOrderNumber(fileNumber);
                          setOrderNumberTouched(true);
                          addNotification(`Номер замовлення підставлено: ${fileNumber}`, "success");
                        }}
                      >
                        <FaArrowUp size={14} aria-hidden="true" />
                      </button>
                    )}
                    {file && (
                      <button
                        type="button"
                        className="new-calc-clear-file"
                        onClick={(event) => {
                          event.stopPropagation();
                          handleClearFile();
                        }}
                      >
                        <FaTrash size={14} />
                      </button>
                    )}
                  </div>
                </div>

                <label className="new-calc-label-row new-calc-label-row--compact new-calc-count-card">
                  <span>{t("orders.newOrderModal.numberOfConstruction")}</span>
                  <input
                    type="number"
                    min="1"
                    value={itemsCount}
                    onChange={(e) => {
                      setItemsCount(e.target.value);
                      setItemsCountTouched(true);
                    }}
                    className="new-calc-input-number"
                  />
                </label>
                {!isEditMode && (duplicateCheck.loading || duplicateCheck.error || duplicateCheck.matches?.length > 0 || duplicateCheck.unchecked?.length > 0) && (
                  <div className={`new-calc-duplicate-warning${duplicateCheck.loading ? " is-checking" : ""}`} role={duplicateCheck.loading ? "status" : "alert"} title={duplicateCheck.loading ? undefined : duplicateCheck.error || zkzDuplicateWarning(duplicateCheck)}>
                    {!duplicateCheck.loading && <strong>Зверніть увагу: </strong>}
                    <span>{duplicateCheck.loading ? "Перевіряємо .zkz серед заявок за останні 7 днів…" : duplicateCheck.error || zkzDuplicateWarning(duplicateCheck)}</span>
                  </div>
                )}

              </div>

              {/* 📸 2. НОВИЙ БЛОК: Завантаження додаткових фотографій */}
              <div className="new-calc-file-upload new-calc-photos-compact">
                <label htmlFor="new-calc-photos" className="new-calc-upload-label" style={{ backgroundColor: "#76b448" }}>
                  <FaCamera className="text-white" size={20} />
                  <span className="text-white">{t("orders.newOrderModal.addImages")}</span>
                  <input
                    type="file"
                    id="new-calc-photos"
                    accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                    multiple // дозволяє виділити кілька файлів одночасно
                    onChange={handlePhotosChange}
                    hidden
                  />
                </label>
                
                {/* Список обраних зображень */}
                <div className="new-calc-photos-list">
                  {photos.map((photo, index) => (
                    <div 
                      key={index} 
                      className="new-calc-file-name new-calc-file-name--photo"
                    >
                      <span className="new-calc-file-name-text">
                        {photo.name} ({(photo.size / 1024).toFixed(1)} KB)
                      </span>
                      <button
                        type="button"
                        className="new-calc-clear-file"
                        onClick={() => handleRemovePhoto(index)}
                      >
                        <FaTrash size={13} />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
              <label className="new-calc-label">
                <span>{t("orders.newOrderModal.comment")}</span>
                <textarea
                  rows={4}
                  value={comment}
                  onChange={(e) => {
                    setComment(e.target.value);
                    setCommentTouched(true);
                  }}
                  className="new-calc-textarea"
                />
              </label>
            </form>
          </div>

          <div className="new-calc-modal-footer">
            <button className="new-calc-btn-cancel" onClick={discardDraft}>
              <FaTimes /> {t("orders.newOrderModal.cancel")}
            </button>
            <button type="button" className="new-calc-btn-save" onClick={handleSubmit} disabled={loading || !draftReady}>
              <FaSave /> {loading
                ? isEditMode
                  ? t("orders.newOrderModal.updating")
                  : t("orders.newOrderModal.creating")
                : t("orders.newOrderModal.save")}
            </button>
          </div>
        </div>
      </div>


      {isClientAddressModalOpen && (
        <ClientAddressModal
          draftKey={draftKey ? draftKey + ":client-address" : null}
          initialValue={{ ...customAddress, contractor_guid: dealerId }}
          useDealerPhone={!isEditMode && (isDealer || (isBackoffice && Boolean(dealerId)))}
          editsOwnPhone={isDealer}
          contractorGuid={dealerId}
          onClose={() => setIsClientAddressModalOpen(false)}
          onSave={(addr) => {
            setCustomAddress((current) => ({ ...current, ...addr }));
            setAddressTouched(true);
            setIsClientAddressModalOpen(false);
          }}
        />
      )}
    </>
  );
};

export default NewCalculationModal;

