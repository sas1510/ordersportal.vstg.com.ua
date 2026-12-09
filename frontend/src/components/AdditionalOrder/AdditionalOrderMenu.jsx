import { useAuthGetRole } from "../../hooks/useAuthGetRole";
import AddReorderModal from "./AddReorderModal";
import "./CalcMenu.css";
import "./AddReorderModal.css";
import { Pencil } from "lucide-react";
import axiosInstance from "../../api/axios";
import { useState } from "react";
import DeleteConfirmModal from "../Orders/DeleteConfirmModal";
import { useTranslation } from "react-i18next";

const EMPTY_EDIT_DATA = { canEdit: false };

export const AdditionalOrderMenu = ({ calc, onEdit, onDelete }) => {
  const {t} = useTranslation();
  const additionalOrder = calc;
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);

  const [editFields, setEditFields] = useState(null);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [documentDetails, setDocumentDetails] = useState(null);
  const [initialEditFields, setInitialEditFields] = useState({});
  const [editing, setEditing] = useState(false);
  const [editError, setEditError] = useState("");
  const [locked, setLocked] = useState(false);
  const documentDate = String(calc.dateRaw || calc.date || "").slice(0, 10);
  const canOpenEditor = calc.guid && /^\d{4}-\d{2}-\d{2}$/.test(documentDate);

  const openEditor = async () => {
    setEditFields({});
    setEditError("");
    setDocumentDetails(null);
    setLoadingDetails(true);
    try {
      const { data } = await axiosInstance.get(`/additional_orders/details/${calc.guid}/`);
      const initial = {
        orderNumber: data.orderNumber || null,
        noOrder: data.noOrder ?? !data.orderNumber,
        nomenclatureLink: data.nomenclatureLink || "",
        nomenclatureQuantity: data.nomenclatureQuantity ?? "",
        orderDeliveryAddress: data.orderDeliveryAddress || "",
        comment: data.comment ?? "",
      };
      setInitialEditFields(initial);
      setEditFields(initial);
      setDocumentDetails(data);
      setLocked(!data.canEdit);
    } catch (error) {
      setEditError(error.response?.data?.error || "Не вдалося завантажити дані дозамовлення.");
    } finally {
      setLoadingDetails(false);
    }
  };

  const saveChanges = async formData => {
    const fields = { orderNumber: formData.orderNumber, noOrder: formData.noOrder, nomenclatureLink: formData.nomenclatureLink, nomenclatureQuantity: formData.quantity,
      orderDeliveryAddress: formData.order_delivery_address, comment: formData.comment };
    if (editing || locked) return false;
    const changes = Object.fromEntries(Object.entries(fields).filter(
      ([key, value]) => value !== initialEditFields[key]
    ));
    if (formData.photos?.length) changes.photos = formData.photos;
    if (!Object.keys(changes).length) return true;
    setEditing(true);
    setEditError("");
    try {
      await axiosInstance.patch("/additional_orders/update_additional_order/", {
        reclamationGUID: calc.guid,
        documentDate,
        ...changes,
      });
      onEdit?.({
        ...calc,
        ...(Object.hasOwn(changes, "orderNumber") ? { orderNumber: changes.orderNumber } : {}),
        ...(Object.hasOwn(changes, "comment") ? { message: changes.comment } : {}),
        ...(Object.hasOwn(changes, "orderDeliveryAddress") ? { orderDeliveryAddress: changes.orderDeliveryAddress } : {}),
        ...(Object.hasOwn(changes, "nomenclatureQuantity") ? { nomenclatureQuantity: changes.nomenclatureQuantity } : {}),
      });
      return true;
    } catch (error) {
      if (error.response?.status === 409) setLocked(true);
      throw error;
    } finally {
      setEditing(false);
    }
  };

  // Шлях до іконки
  const deleteIcon = "/assets/icons/DeleteIcon.png";

  const managerAssigned =
    additionalOrder.managerName &&
    additionalOrder.managerName.trim() !== "" &&
    additionalOrder.managerName !== "Не вказано";

  const handleDeleteClick = (e) => {
    e.stopPropagation();
    if (managerAssigned) return;
    setIsDeleteModalOpen(true);
  };

  const { isReadOnly } = useAuthGetRole({ afterSales: true });
  if (isReadOnly) return null;
  return (
    <div className="summary-item small row no-wrap gap-10 align-center" onClick={(e) => e.stopPropagation()}>
      {canOpenEditor && !managerAssigned && !locked && <button type="button" className="additional-order-edit-icon" title="Редагувати дозамовлення" aria-label="Редагувати дозамовлення" data-after-sales-display="inline-block"
        onClick={openEditor}><Pencil size={18} aria-hidden="true" /></button>}
      {editFields && <AddReorderModal
        isOpen={true}
        onClose={() => setEditFields(null)}
        onSave={saveChanges}
        initialOrderNumber={calc.orderNumber}
        initialContractorGuid={documentDetails?.contractorGUID}
        editData={documentDetails || EMPTY_EDIT_DATA}
        detailsLoading={loadingDetails}
        externalError={editError}
      />}
      <img
        data-after-sales-display="inline-block" src={deleteIcon}
        alt="Видалити"
        title={
        managerAssigned
          ? t("additional_order.cannot_delete_manager", { name: additionalOrder.managerName })
          : t("additional_order.delete_sub_orders")
      }
        onClick={handleDeleteClick}
        className={` object-contain transition-all ${
          managerAssigned
            ? "opacity-20 grayscale cursor-not-allowed"
            : "icon-delete-red cursor-pointer active:scale-95"
        }`}
      />

      {/* Універсальна модалка підтвердження видалення */}
      {isDeleteModalOpen && (
        <DeleteConfirmModal
          isOpen={isDeleteModalOpen}
          onClose={() => setIsDeleteModalOpen(false)}
          itemData={additionalOrder}
          itemType="additionalOrder"
          onDeleted={onDelete}
        />
      )}
    </div>
  );
};
