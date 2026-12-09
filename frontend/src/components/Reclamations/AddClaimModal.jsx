// import React, { useState, useEffect, useRef, useCallback } from "react";
// import { createPortal } from "react-dom";
// import axiosInstance from "../../api/axios";
// import { FaTimes, FaPlus, FaClipboardList, FaUserAlt } from "react-icons/fa";
// import "./AddClaimModal.css";
// import CustomSelect from "./CustomSelect";
// import DealerSelect from "../../pages/DealerSelect";
// import { useNotification } from "../../hooks/useNotification";
// import { useAuthGetRole } from "../../hooks/useAuthGetRole";

// import { useTranslation } from "react-i18next";

// export default function AddClaimModal({
//   isOpen,
//   onClose,
//   onSave,
//   initialOrderNumber = "",
//   initialOrderGUID = "",
// }) {

//   const {t} = useTranslation();
//   const { addNotification } = useNotification();

//   const {  role } = useAuthGetRole();
//   const _isAdmin = role === "admin";
//   const isManager = ["manager", "region_manager", "admin"].includes(role);

//   const [orderNumber, setOrderNumber] = useState(initialOrderNumber);
//   const [claimDate, setClaimDate] = useState("");
//   const [reasonLink, setReasonLink] = useState("");
//   const [solutionLink, setSolutionLink] = useState("");
//   const [description, setDescription] = useState("");

//   const [photos, setPhotos] = useState([]);
//   const [loading, setLoading] = useState(false);

//   const [reasonOptions, setReasonOptions] = useState([]);
//   const [solutionOptions, setSolutionOptions] = useState([]);

//   const [seriesOptions, setSeriesOptions] = useState([]);
//   const [selectedSeries, setSelectedSeries] = useState([]);
//   const [orderNotFound, setOrderNotFound] = useState(false);

//   const [dealerId, setDealerId] = useState("");


//   const [fetchErrors, setFetchErrors] = useState({
//     reasons: null,
//     solutions: null,
//     series: null,
//   });

//   const fileInputRef = useRef(null);

//   useEffect(() => {
//     const handleEsc = (event) => {
//       if (event.key === "Escape") {
//         onClose();
//       }
//     };

//     if (isOpen) {
//       window.addEventListener("keydown", handleEsc);
//     }

  
//     return () => {
//       window.removeEventListener("keydown", handleEsc);
//     };
//   }, [isOpen, onClose]);


//   useEffect(() => {
//     document.body.style.overflow = isOpen ? "hidden" : "";
//   }, [isOpen]);


//   useEffect(() => {
//     if (isOpen) setOrderNumber(initialOrderNumber);
//   }, [isOpen, initialOrderNumber]);


//   const fetchReasons = async () => {
//     if (!isOpen) return;
//     setFetchErrors((p) => ({ ...p, reasons: null }));
//     try {
//       const res = await axiosInstance.get("/complaints/issues/");
//       setReasonOptions(res.data?.issues || []);
//     } catch {
//       setReasonOptions([]);
//       setFetchErrors((p) => ({
//         ...p,
//         reasons: "Помилка завантаження причин рекламації",
//       }));
//     }
//   };

//   useEffect(() => {
//     fetchReasons();
//   }, [isOpen]);

//   const fetchSolutions = useCallback(async () => {
//     if (!reasonLink) {
//       setSolutionOptions([]);
//       setSolutionLink("");
//       return;
//     }
//     setFetchErrors((p) => ({ ...p, solutions: null }));
//     try {
//       const res = await axiosInstance.get(`/complaints/solutions/${reasonLink}/`);
//       setSolutionOptions(res.data?.solutions || []);
//     } catch {
//       setSolutionOptions([]);
//       setFetchErrors((p) => ({
//         ...p,
//         solutions: "Помилка завантаження варіантів вирішення",
//       }));
//     }
//   }, [reasonLink]); 

  
//   useEffect(() => {
//     fetchSolutions();
//   }, [fetchSolutions]);


//   const fetchSeries = useCallback(async () => {
//     if (!orderNumber) {
//       setSeriesOptions([]);
//       setSelectedSeries([]);
//       setOrderNotFound(false);
//       setFetchErrors((p) => ({ ...p, series: null }));
//       return;
//     }

//     setFetchErrors((p) => ({ ...p, series: null }));
//     try {
//       const res = await axiosInstance.get(
//         `/complaints/get_series/${orderNumber}/`,
//       );

//       if (!res.data?.series?.length) {
//         setSeriesOptions([]);
//         setSelectedSeries([]);
//         setOrderNotFound(true);
//       } else {
//         setSeriesOptions(res.data.series);
//         setSelectedSeries([]);
//         setOrderNotFound(false);
//       }
//     } catch {
//       setSeriesOptions([]);
//       setOrderNotFound(false);
//       setFetchErrors((p) => ({
//         ...p,
//         series: "Не вдалося отримати дані про серії конструкцій",
//       }));
//     }
//   }, [orderNumber]); 

//   useEffect(() => {
//     fetchSeries();
//   }, [fetchSeries]);


//   const handleAddPhotos = (e) => {
//     const files = Array.from(e.target.files);
//     if (files.length) setPhotos((p) => [...p, ...files]);
//     e.target.value = null;
//   };

//   const removePhoto = (index) => {
//     setPhotos((p) => p.filter((_, i) => i !== index));
//   };


//   const resetForm = () => {
//     setOrderNumber("");
// //     setClaimDate("");
//     setReasonLink("");
//     setSolutionLink("");
//     setDescription("");
//     setPhotos([]);
//     setSeriesOptions([]);
//     setSelectedSeries([]);
//     setOrderNotFound(false);
//     setDealerId(initialContractorGuid || "");
//     setFetchErrors({ reasons: null, solutions: null, series: null });
//   };

//   const handleCloseWithReset = () => {
//     resetForm();
//     onClose();
//   };


//   const handleSubmit = async (e) => {
//     e.preventDefault();

//     if (orderNotFound) return;

//     if (isManager && !dealerId) {
//       addNotification("Оберіть дилера", "error");
//       return;
//     }

//     setLoading(true);

//     try {
//       const photosBase64 = await Promise.all(
//         photos.map(
//           (file) =>
//             new Promise((resolve, reject) => {
//               const reader = new FileReader();
//               reader.onload = () =>
//                 resolve({
//                   photo_name: file.name,
//                   photo_base64: reader.result.split(",")[1],
//                 });
//               reader.onerror = reject;
//               reader.readAsDataURL(file);
//             }),
//         ),
//       );

//       const payload = {
//         ...(isManager && dealerId && { contractor_guid: dealerId }),

//         order_number: orderNumber.trim(),
//         order_GUID: initialOrderGUID,

// //         order_define_date: claimDate,
//         complaint_date: new Date().toISOString(),

//         issue: reasonLink,
//         solution: solutionLink,
//         description,

//         series: selectedSeries.map((link) => {
//           const serie = seriesOptions.find((s) => s.SeriesLink === link);
//           return {
//             serie_link: link,
//             serie_name: serie?.Name || "",
//           };
//         }),

//         photos: photosBase64,
//       };

//       await axiosInstance.post("/complaints/create_complaints/", payload, {
//         headers: { "Content-Type": "application/json" },
//       });

//       addNotification("Рекламацію успішно додано", "success");
//       onSave?.();
//       handleCloseWithReset();
//     } catch (err) {
//       console.error(err);
//       addNotification(
//         err.response?.data?.error || "Помилка при створенні рекламації",
//         "error",
//       );
//     } finally {
//       setLoading(false);
//     }
//   };

//   if (!isOpen) return null;


//   return createPortal(
//     <div className="claim-modal-overlay" onClick={handleCloseWithReset}>
//       <div className="claim-modal-window" onClick={(e) => e.stopPropagation()}>
//         <div className="claim-modal-header">
//           <div className="header-content">
//             <span className="claim-icon">
//               <FaClipboardList />
//             </span>
//             <h3>Додати рекламацію</h3>
//           </div>
//           <FaTimes className="claim-close-btn" onClick={handleCloseWithReset} />
//         </div>

//         <form className="claim-form" onSubmit={handleSubmit}>
//           <div className="claim-row column">
//             <div className="row ai-center gap-10 w-100">
//               <span className="label-text">Номер замовлення:</span>
//               <input
//                 className="claim-input"
//                 value={orderNumber}
//                 onChange={(e) => setOrderNumber(e.target.value)}
//                 required
//               />
//             </div>
//             {orderNotFound && (
//               <span className="error-text">Замовлення не знайдено</span>
//             )}
//             {fetchErrors.series && (
//               <div className="error-inline-retry">
//                 <span>{fetchErrors.series}</span>
//                 <button type="button" onClick={fetchSeries}>
//                   Повторити
//                 </button>
//               </div>
//             )}
//           </div>

// //           {isManager && (
//             <div className="claim-row">
//               <span className="label-text flex items-center gap-2">
//                 <FaUserAlt /> Дилер:
//               </span>
//               <DealerSelect value={dealerId} onChange={setDealerId} />
//             </div>
//           )}

//           {seriesOptions.length > 0 && (
//             <div className="claim-label">
//               <span>Виберіть серії:</span>
//               <div className="series-list">
//                 {seriesOptions.map((s) => (
//                   <label key={s.SeriesLink} className="series-item">
//                     <input
//                       type="checkbox"
//                       checked={selectedSeries.includes(s.SeriesLink)}
//                       onChange={() =>
//                         setSelectedSeries((p) =>
//                           p.includes(s.SeriesLink)
//                             ? p.filter((x) => x !== s.SeriesLink)
//                             : [...p, s.SeriesLink],
//                         )
//                       }
//                     />
//                     {s.Name} ({s.FullName})
//                   </label>
//                 ))}
//               </div>
//             </div>
//           )}

//           <div className="claim-row">
//             <label className="claim-label">
//               <span>Дата доставки:</span>
//               <input
//                 type="date"
//                 className="claim-input"
//                 value={deliveryDate}
//                 onChange={(e) => setDeliveryDate(e.target.value)}
//                 required
//               />
//             </label>

//             <label className="claim-label">
//               <span>Дата рекламації:</span>
//               <input
//                 type="date"
//                 className="claim-input"
//                 value={claimDate}
//                 onChange={(e) => setClaimDate(e.target.value)}
//                 required
//               />
//             </label>
//           </div>

//           <div className="claim-select-container">
//             <CustomSelect
//               label="Причина рекламації:"
//               options={reasonOptions}
//               value={reasonLink}
//               onChange={setReasonLink}
//             />
//             {fetchErrors.reasons && (
//               <div className="error-inline-retry">
//                 <span>{fetchErrors.reasons}</span>
//                 <button type="button" onClick={fetchReasons}>
//                   Повторити
//                 </button>
//               </div>
//             )}
//           </div>

//           <div className="claim-select-container">
//             <CustomSelect
//               label="Варіант вирішення:"
//               options={solutionOptions}
//               value={solutionLink}
//               onChange={setSolutionLink}
//               disabled={!solutionOptions.length}
//             />
//             {fetchErrors.solutions && (
//               <div className="error-inline-retry">
//                 <span>{fetchErrors.solutions}</span>
//                 <button type="button" onClick={fetchSolutions}>
//                   Повторити
//                 </button>
//               </div>
//             )}
//           </div>

//           <label className="claim-label">
//             <span>Опис:</span>
//             <textarea
//               rows={4}
//               className="claim-textarea"
//               value={description}
//               onChange={(e) => setDescription(e.target.value)}
//               required
//             />
//           </label>

//           <div className="claim-label row justify-between align-center">
//             <span>Фото рекламації:</span>
//             <button
//               type="button"
//               className="add-photo-btn"
//               onClick={() => fileInputRef.current.click()}
//             >
//               <FaPlus /> Додати фото
//             </button>
//           </div>

//           <input
//             ref={fileInputRef}
//             type="file"
//             accept="image/*"
//             multiple
//             hidden
//             onChange={handleAddPhotos}
//           />

//           {photos.length > 0 && (
//             <div className="photo-preview">
//               {photos.map((f, i) => (
//                 <div key={i} className="photo-item">
//                   <img
//                     src={URL.createObjectURL(f)}
//                     alt=""
//                     className="photo-thumb"
//                   />
//                   <button
//                     type="button"
//                     className="claim-clear-file"
//                     onClick={() => removePhoto(i)}
//                   >
//                     ×
//                   </button>
//                 </div>
//               ))}
//             </div>
//           )}

//           <div className="claim-modal-footer">
//             <button
//               type="button"
//               className="claim-btn-cancel"
//               onClick={handleCloseWithReset}
//             >
//               <FaTimes /> Відмінити
//             </button>

//             <button
//               type="submit"
//               className="claim-btn-save"
//               disabled={loading || orderNotFound}
//             >
//               {loading ? (
//                 "Завантаження..."
//               ) : (
//                 <>
//                   <FaPlus /> Додати рекламацію
//                 </>
//               )}
//             </button>
//           </div>
//         </form>
//       </div>
//     </div>,
//     document.body,
//   );
// }
import React, { useState, useEffect, useRef, useCallback } from "react";
import { createPortal } from "react-dom";
import axiosInstance from "../../api/axios";
import { FaTimes, FaPlus, FaClipboardList, FaUserAlt } from "react-icons/fa";
import "./AddClaimModal.css";
import CustomSelect from "./CustomSelect";
import DealerSelect from "../../pages/DealerSelect";
import { useNotification } from "../../hooks/useNotification";
import { useAuthGetRole } from "../../hooks/useAuthGetRole";
import { useTranslation } from "react-i18next"; 

export default function AddClaimModal({
  isOpen,
  onClose,
  onSave,
  initialOrderNumber = "",
  initialOrderGUID = "",
  initialContractorGuid = "",
}) {
  const { t, i18n } = useTranslation(); // 🔥 Хук перекладу
  const { addNotification } = useNotification();

  const { isBackoffice } = useAuthGetRole();
  const isManager = isBackoffice;

  const [orderNumber, setOrderNumber] = useState(initialOrderNumber);
  const normalizedOrderNumber = orderNumber.trim();
  const [orderDeliveryAddress, setOrderDeliveryAddress] = useState("");
  const [manualDeliveryAddress, setManualDeliveryAddress] = useState("");
  const [deliveryAddressMode, setDeliveryAddressMode] = useState("order");
  const [claimDate, setClaimDate] = useState("");
  const [reasonLink, setReasonLink] = useState("");
  const [solutionLink, setSolutionLink] = useState("");
  const [validationErrors, setValidationErrors] = useState({
    reason: false,
    solution: false,
  });
  const [description, setDescription] = useState("");

  const [photos, setPhotos] = useState([]);
  const [videos, setVideos] = useState([]);
  const [loading, setLoading] = useState(false);

  const [reasonOptions, setReasonOptions] = useState([]);
  const [solutionOptions, setSolutionOptions] = useState([]);

  const [seriesOptions, setSeriesOptions] = useState([]);
  const [selectedSeries, setSelectedSeries] = useState([]);
  const [orderNotFound, setOrderNotFound] = useState(false);

  const [dealerId, setDealerId] = useState("");

  const [fetchErrors, setFetchErrors] = useState({
    reasons: null,
    solutions: null,
    series: null,
    address: null,
  });

  const fileInputRef = useRef(null);
  const videoInputRef = useRef(null);

  useEffect(() => {
    const handleEsc = (event) => {
      if (event.key === "Escape") onClose();
    };
    if (isOpen) window.addEventListener("keydown", handleEsc);
    return () => window.removeEventListener("keydown", handleEsc);
  }, [isOpen, onClose]);

  useEffect(() => {
    document.body.style.overflow = isOpen ? "hidden" : "";
  }, [isOpen]);

  useEffect(() => {
    if (isOpen) {
      setOrderNumber(initialOrderNumber);
      setDealerId(initialContractorGuid || "");
    }
  }, [isOpen, initialOrderNumber, initialContractorGuid]);

  const resolvedLanguage = (i18n.resolvedLanguage || i18n.language || "uk")
    .toLowerCase()
    .split("-")[0];

  const translateOptionsForLanguage = useCallback(
    async (items = []) => {
      if (resolvedLanguage === "uk") {
        return items;
      }

      return Promise.all(
        items.map(async (item) => {
          try {
            const response = await fetch(
              `https://api.mymemory.translated.net/get?q=${encodeURIComponent(item.Name)}&langpair=uk|${resolvedLanguage}`,
            );
            const data = await response.json();
            const translatedText = data?.responseData?.translatedText?.trim();

            return {
              ...item,
              Name: translatedText || item.Name,
            };
          } catch {
            return item;
          }
        }),
      );
    },
    [resolvedLanguage],
  );

  const fetchReasons = async () => {
    if (!isOpen) return;

    setFetchErrors((p) => ({ ...p, reasons: null }));

    try {
      const res = await axiosInstance.get("/complaints/issues/");
      const issues = await translateOptionsForLanguage(res.data?.issues || []);
      setReasonOptions(issues);
    } catch {
      setFetchErrors((p) => ({ ...p, reasons: t("add_claim.errors.reasons") }));
    }
  };

  useEffect(() => {
    fetchReasons();
  }, [isOpen, resolvedLanguage]);

  const fetchSolutions = useCallback(async () => {
    if (!reasonLink) {
      setSolutionOptions([]);
      setSolutionLink("");
      return;
    }
    setFetchErrors((p) => ({ ...p, solutions: null }));
    try {
      const res = await axiosInstance.get(`/complaints/solutions/${reasonLink}/`);
      const solutions = await translateOptionsForLanguage(res.data?.solutions || []);
      setSolutionOptions(solutions);
    } catch {
      setSolutionOptions([]);
      setFetchErrors((p) => ({ ...p, solutions: t("add_claim.errors.solutions") }));
    }
  }, [reasonLink, t, translateOptionsForLanguage]);

  useEffect(() => {
    fetchSolutions();
  }, [fetchSolutions]);

  const fetchSeries = useCallback(async () => {
    if (!normalizedOrderNumber) {
      setSeriesOptions([]);
      setSelectedSeries([]);
      setOrderNotFound(false);
      setFetchErrors((p) => ({ ...p, series: null }));
      return;
    }
    if (isManager && !dealerId) {
      setSeriesOptions([]);
      setSelectedSeries([]);
      setOrderNotFound(false);
      return;
    }
    setFetchErrors((p) => ({ ...p, series: null }));
    try {
      const res = await axiosInstance.get(`/complaints/get_series/${encodeURIComponent(normalizedOrderNumber)}/`, {
        params: isManager ? { contractor: dealerId } : undefined,
      });
      if (!res.data?.series?.length) {
        setSeriesOptions([]);
        setSelectedSeries([]);
        setOrderNotFound(true);
      } else {
        setSeriesOptions(res.data.series);
        setSelectedSeries([]);
        setOrderNotFound(false);
      }
    } catch {
      setSeriesOptions([]);
      setOrderNotFound(false);
      setFetchErrors((p) => ({ ...p, series: t("add_claim.errors.series") }));
    }
  }, [dealerId, isManager, normalizedOrderNumber, t]);

  useEffect(() => {
    fetchSeries();
  }, [fetchSeries]);

  const fetchDeliveryAddress = useCallback(async () => {
    if (!normalizedOrderNumber) {
      setOrderDeliveryAddress("");
      setFetchErrors((previous) => ({ ...previous, address: null }));
      return;
    }
    if (isManager && !dealerId) {
      setOrderDeliveryAddress("");
      setFetchErrors((previous) => ({ ...previous, address: null }));
      return;
    }

    setFetchErrors((previous) => ({ ...previous, address: null }));
    try {
      const response = await axiosInstance.get(
        `/complaints/delivery-address/${encodeURIComponent(normalizedOrderNumber)}/`,
        { params: isManager ? { contractor: dealerId } : undefined },
      );
      setOrderDeliveryAddress(response.data?.address || "");
    } catch {
      setOrderDeliveryAddress("");
      setFetchErrors((previous) => ({
        ...previous,
        address: t("add_claim.errors.address"),
      }));
    }
  }, [dealerId, isManager, normalizedOrderNumber, t]);

  useEffect(() => {
    fetchDeliveryAddress();
  }, [fetchDeliveryAddress]);

  const handleAddPhotos = (e) => {
    const files = Array.from(e.target.files);
    if (files.length) setPhotos((p) => [...p, ...files]);
    e.target.value = null;
  };

  const removePhoto = (index) => {
    setPhotos((p) => p.filter((_, i) => i !== index));
  };

  const resetForm = () => {
    setOrderNumber("");
    setOrderDeliveryAddress("");
    setManualDeliveryAddress("");
    setDeliveryAddressMode("order");
    setClaimDate("");
    setReasonLink("");
    setSolutionLink("");
    setValidationErrors({ reason: false, solution: false });
    setDescription("");
    setPhotos([]);
    setVideos([]);
    setSeriesOptions([]);
    setSelectedSeries([]);
    setOrderNotFound(false);
    setDealerId(initialContractorGuid || "");
    setFetchErrors({ reasons: null, solutions: null, series: null, address: null });
  };

  const handleCloseWithReset = () => {
    resetForm();
    onClose();
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (orderNotFound) return;
    if (isManager && !dealerId) {
      addNotification(t("add_claim.select_dealer"), "error");
      return;
    }

    const missingReason = !String(reasonLink || "").trim();
    const missingSolution = !String(solutionLink || "").trim();
    if (missingReason || missingSolution) {
      setValidationErrors({
        reason: missingReason,
        solution: missingSolution,
      });

      const message = missingReason && missingSolution
        ? t("add_claim.validation.reason_and_solution_required")
        : missingReason
          ? t("add_claim.validation.reason_required")
          : t("add_claim.validation.solution_required");
      addNotification(message, "error");
      return;
    }

    setValidationErrors({ reason: false, solution: false });
    setLoading(true);
    try {
      const photosBase64 = await Promise.all(
        photos.map((file) => new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve({ photo_name: file.name, photo_base64: reader.result.split(",")[1] });
          reader.onerror = reject;
          reader.readAsDataURL(file);
        }))
      );

      const payload = {
        ...(isManager && dealerId && { contractor_guid: dealerId }),
        order_number: normalizedOrderNumber,
        order_GUID: initialOrderGUID,
        order_delivery_address: (deliveryAddressMode === "order" ? orderDeliveryAddress : manualDeliveryAddress).trim(),
        order_define_date: claimDate,
        complaint_date: new Date().toISOString(),
        issue: reasonLink,
        solution: solutionLink,
        description,
        series: selectedSeries.map((link) => {
          const serie = seriesOptions.find((s) => s.SeriesLink === link);
          return { serie_link: link, serie_name: serie?.Name || "" };
        }),
        photos: photosBase64,
      };

      let body = payload;
      if (videos.length) {
        body = new FormData();
        for (const [key, value] of Object.entries(payload)) {
          if (value != null) body.append(key, typeof value === "object" ? JSON.stringify(value) : value);
        }
        videos.forEach(video => body.append("videos", video));
      }
      const { data } = await axiosInstance.post("/complaints/create_complaints/", body);
      if (data.failedVideos?.length) {
        addNotification("Рекламацію створено. Не підтверджено додавання відео: " + data.failedVideos.join(", "), "error");
      } else {
        addNotification(t("add_claim.success_msg"), "success");
      }
      onSave?.();
      handleCloseWithReset();
    } catch (err) {
      addNotification(err.response?.data?.error || t("add_claim.error_default"), "error");
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return createPortal(
    <div className="claim-modal-overlay" onClick={handleCloseWithReset}>
      <div className="claim-modal-window" onClick={(e) => e.stopPropagation()}>
        <div className="claim-modal-header">
          <div className="header-content">
            <span className="claim-icon"><FaClipboardList /></span>
            <h3>{t("add_claim.title")}</h3>
          </div>
          <FaTimes className="claim-close-btn" onClick={handleCloseWithReset} />
        </div>

        <form className="claim-form" onSubmit={handleSubmit}>
          <div className="claim-row column">
            <div className="row ai-center gap-10 w-100">
              <span className="label-text">{t("add_claim.order_number")}</span>
              <input
                className="claim-input"
                value={orderNumber}
                onChange={(e) => setOrderNumber(e.target.value)}
                required
              />
            </div>
            {orderNotFound && <span className="error-text">{t("add_claim.order_not_found")}</span>}
            {fetchErrors.series && (
              <div className="error-inline-retry">
                <span>{fetchErrors.series}</span>
                <button type="button" onClick={fetchSeries}>{t("add_claim.retry")}</button>
              </div>
            )}
          </div>

          {isManager && (
            <div className="claim-row">
              <span className="label-text flex items-center gap-2">
                <FaUserAlt /> {t("add_claim.dealer")}
              </span>
              <DealerSelect value={dealerId} onChange={setDealerId} />
            </div>
          )}

          {seriesOptions.length > 0 && (
            <div className="claim-label">
              <span>{t("add_claim.select_series")}</span>
              <div className="series-list">
                {seriesOptions.map((s) => (
                  <label key={s.SeriesLink} className="series-item">
                    <input
                      type="checkbox"
                      checked={selectedSeries.includes(s.SeriesLink)}
                      onChange={() => setSelectedSeries((p) => p.includes(s.SeriesLink) ? p.filter((x) => x !== s.SeriesLink) : [...p, s.SeriesLink])}
                    />
                    {s.Name} ({s.FullName})
                  </label>
                ))}
              </div>
            </div>


          )}

          <div className="claim-row column">
            <span className="label-text">{t("add_claim.delivery_address")}</span>
            <label className="series-item">
              <input
                type="radio"
                name="claim-delivery-address"
                checked={deliveryAddressMode === "order"}
                onChange={() => setDeliveryAddressMode("order")}
              />
              <span>{orderDeliveryAddress || t("add_claim.use_order_delivery_address")}</span>
            </label>
            <label className="series-item">
              <input
                type="radio"
                name="claim-delivery-address"
                checked={deliveryAddressMode === "manual"}
                onChange={() => setDeliveryAddressMode("manual")}
              />
              <span>{t("add_claim.enter_delivery_address")}</span>
            </label>
            {deliveryAddressMode === "manual" && (
              <textarea
                className="claim-input"
                value={manualDeliveryAddress}
                onChange={(event) => setManualDeliveryAddress(event.target.value)}
                placeholder={t("add_claim.select_delivery_address")}
                rows={2}
              />
            )}
            {fetchErrors.address && (
              <div className="error-inline-retry">
                <span>{fetchErrors.address}</span>
                <button type="button" onClick={fetchDeliveryAddress}>
                  {t("add_claim.retry")}
                </button>
              </div>
            )}
          </div>


          <div className="claim-row">
            <label className="claim-label">
              <span>{t("add_claim.claim_date")}</span>
              <input type="date" className="claim-input" value={claimDate} onChange={(e) => setClaimDate(e.target.value)} required />
            </label>
          </div>

          <div className="claim-select-container">
            <CustomSelect
              label={t("add_claim.reason_label")}
              options={reasonOptions}
              value={reasonLink}
              error={validationErrors.reason}
              onChange={(value) => {
                setReasonLink(value);
                setSolutionLink("");
                setValidationErrors((previous) => ({
                  ...previous,
                  reason: false,
                  solution: false,
                }));
              }}
            />
            {validationErrors.reason && (
              <span className="claim-validation-error">
                {t("add_claim.validation.reason_required")}
              </span>
            )}
            {fetchErrors.reasons && (
              <div className="error-inline-retry">
                <span>{fetchErrors.reasons}</span>
                <button type="button" onClick={fetchReasons}>{t("add_claim.retry")}</button>
              </div>
            )}
          </div>

          <div className="claim-select-container">
            <CustomSelect
              label={t("add_claim.solution_label")}
              options={solutionOptions}
              value={solutionLink}
              error={validationErrors.solution}
              onChange={(value) => {
                setSolutionLink(value);
                setValidationErrors((previous) => ({
                  ...previous,
                  solution: false,
                }));
              }}
              disabled={!solutionOptions.length}
            />
            {validationErrors.solution && (
              <span className="claim-validation-error">
                {t("add_claim.validation.solution_required")}
              </span>
            )}
            {fetchErrors.solutions && (
              <div className="error-inline-retry">
                <span>{fetchErrors.solutions}</span>
                <button type="button" onClick={fetchSolutions}>{t("add_claim.retry")}</button>
              </div>
            )}
          </div>

          <label className="claim-label">
            <span>{t("add_claim.description_label")}</span>
            <textarea rows={4} className="claim-textarea" value={description} onChange={(e) => setDescription(e.target.value)} required />
          </label>

          <div className="claim-label row justify-between align-center">
            <span>{t("add_claim.photos_label")}</span>
            <button type="button" className="add-photo-btn" onClick={() => fileInputRef.current.click()}>
              <FaPlus /> {t("add_claim.add_photo")}
            </button>
          </div>

          <input ref={fileInputRef} type="file" accept="image/*" multiple hidden onChange={handleAddPhotos} />
          {photos.length > 0 && (
            <div className="photo-preview">
              {photos.map((f, i) => (
                <div key={i} className="photo-item">
                  <img src={URL.createObjectURL(f)} alt="" className="photo-thumb" />
                  <button type="button" className="claim-clear-file" onClick={() => removePhoto(i)}>×</button>
                </div>
              ))}
            </div>
          )}

          <section className="claim-video-section" aria-label="Відео рекламації">
            <div className="claim-video-header">
              <div><strong>Відео рекламації</strong><small>До 25 МБ на файл · рекомендовано MP4</small></div>
              <button type="button" className="add-photo-btn" disabled={loading} onClick={() => videoInputRef.current?.click()}>
                <FaPlus /> Додати відео
              </button>
            </div>
            <input ref={videoInputRef} type="file" accept="video/*" multiple hidden disabled={loading} onChange={event => {
              const files = Array.from(event.target.files ?? []);
              const valid = files.filter(file => file.type.startsWith("video/") && file.size > 0 && file.size <= 25 * 1024 * 1024);
              if (valid.length !== files.length) addNotification("Оберіть відеофайл до 25 МБ.", "error");
              setVideos(previous => [...previous, ...valid]);
              event.target.value = "";
            }} />
            {videos.length > 0 && <ul className="claim-video-list">
              {videos.map((video, index) => <li key={index}>
                <span className="claim-video-name" title={video.name}>{video.name}</span>
                <small>{(video.size / (1024 * 1024)).toLocaleString("uk-UA", { maximumFractionDigits: 2 })} МБ</small>
                <button type="button" disabled={loading} aria-label={`Прибрати ${video.name}`}
                  onClick={() => setVideos(previous => previous.filter((_, item) => item !== index))}><FaTimes /></button>
              </li>)}
            </ul>}
          </section>

          <div className="claim-modal-footer">
            <button type="button" className="claim-btn-cancel" onClick={handleCloseWithReset}>
              <FaTimes /> {t("add_claim.btn_cancel")}
            </button>
            <button type="submit" className="claim-btn-save" disabled={loading || orderNotFound}>
              {loading ? t("add_claim.loading") : <><FaPlus /> {t("add_claim.btn_save")}</>}
            </button>
          </div>
        </form> 
      </div>
    </div>,
    document.body
  );
}
