/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 5.4 : propriétés des fiches clients (administrateurs de l'espace).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { setToast } from "@plane/blocks/toast";
import { inputClass } from "./customer-dialog";
import type { TPlusCustomerProperty, TPlusPropertyType } from "./service";
import { plusCustomerService } from "./service";

export const PROPERTY_TYPE_LABELS: Record<string, string> = {
  TEXT: "Texte",
  DECIMAL: "Nombre",
  BOOLEAN: "Oui / non",
  DATETIME: "Date",
  OPTION: "Liste de choix",
  URL: "Lien",
  EMAIL: "E-mail",
  RELATION: "Relation",
  FILE: "Fichier",
};

const CREATABLE: TPlusPropertyType[] = ["TEXT", "DECIMAL", "BOOLEAN", "DATETIME", "OPTION", "URL", "EMAIL"];

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onChanged: () => void;
  workspaceSlug: string;
  properties: TPlusCustomerProperty[];
};

export const PlusCustomerPropertiesDialog = observer(function PlusCustomerPropertiesDialog(props: Props) {
  const { isOpen, onClose, onChanged, workspaceSlug, properties } = props;
  const [name, setName] = useState("");
  const [type, setType] = useState<TPlusPropertyType>("TEXT");
  const [options, setOptions] = useState("");
  const [isMulti, setIsMulti] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const add = async () => {
    if (!name.trim()) return;
    setIsSaving(true);
    try {
      await plusCustomerService.createProperty(workspaceSlug, {
        display_name: name.trim(),
        property_type: type,
        is_multi: type === "OPTION" ? isMulti : false,
        options:
          type === "OPTION"
            ? options
                .split(",")
                .map((o) => o.trim())
                .filter(Boolean)
                .map((o) => ({ name: o }))
            : undefined,
      });
      setName("");
      setOptions("");
      setIsMulti(false);
      onChanged();
      setToast({ type: "success", title: "Propriété ajoutée" });
    } catch (error) {
      setToast({ type: "error", title: "Propriété non ajoutée", message: (error as Error).message });
    } finally {
      setIsSaving(false);
    }
  };

  const remove = async (property: TPlusCustomerProperty) => {
    try {
      await plusCustomerService.deleteProperty(workspaceSlug, property.id);
      onChanged();
      setToast({ type: "success", title: `« ${property.display_name} » supprimée` });
    } catch (error) {
      setToast({ type: "error", title: "Suppression impossible", message: (error as Error).message });
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="md" aria-label="Propriétés des clients">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>Propriétés des clients</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-4">
              {properties.length === 0 ? (
                <p className="text-body-xs-regular text-tertiary">Aucune propriété pour l&apos;instant.</p>
              ) : (
                <ul className="flex flex-col divide-y divide-subtle rounded-md border border-subtle">
                  {properties.map((property) => (
                    <li key={property.id} className="flex items-center justify-between gap-3 px-3 py-2">
                      <div className="min-w-0">
                        <p className="truncate text-body-sm-medium text-primary">{property.display_name}</p>
                        <p className="truncate text-caption-md-regular text-tertiary">
                          {PROPERTY_TYPE_LABELS[property.property_type]}
                          {property.options.length > 0 && ` : ${property.options.map((o) => o.name).join(", ")}`}
                        </p>
                      </div>
                      <Button
                        stretch="auto"
                        variant="ghost"
                        size="sm"
                        label="Supprimer"
                        onClick={() => void remove(property)}
                      />
                    </li>
                  ))}
                </ul>
              )}
              <div className="flex flex-col gap-2 rounded-md border border-subtle bg-layer-2 p-3">
                <span className="text-body-xs-semibold text-secondary">Nouvelle propriété</span>
                <div className="grid grid-cols-[1fr_10rem] gap-2">
                  <input
                    className={inputClass}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Ex. Offre souscrite"
                    aria-label="Nom de la propriété"
                  />
                  <select
                    className={inputClass}
                    value={type}
                    onChange={(e) => setType(e.target.value as TPlusPropertyType)}
                    aria-label="Type de la propriété"
                  >
                    {CREATABLE.map((t) => (
                      <option key={t} value={t}>
                        {PROPERTY_TYPE_LABELS[t]}
                      </option>
                    ))}
                  </select>
                </div>
                {type === "OPTION" && (
                  <>
                    <input
                      className={inputClass}
                      value={options}
                      onChange={(e) => setOptions(e.target.value)}
                      placeholder="Choix séparés par des virgules"
                      aria-label="Choix"
                    />
                    <label className="flex items-center gap-2 text-body-xs-regular text-secondary">
                      <input type="checkbox" checked={isMulti} onChange={(e) => setIsMulti(e.target.checked)} />
                      Plusieurs choix possibles
                    </label>
                  </>
                )}
                <div>
                  <Button
                    stretch="auto"
                    variant="primary"
                    size="sm"
                    label="Ajouter"
                    loading={isSaving}
                    disabled={!name.trim() || isSaving}
                    onClick={() => void add()}
                  />
                </div>
              </div>
            </div>
          </DialogBody>
        </DialogMain>
      </DialogContent>
    </Dialog>
  );
});
