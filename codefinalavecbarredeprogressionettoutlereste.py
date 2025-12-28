import cv2
from pylibdmtx.pylibdmtx import decode
import re
from concurrent.futures import ThreadPoolExecutor
import time
import numpy as np
import json
import sys
import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk


# ==========================================================
# 🔢 CONVERSION BASE62 → DÉCIMAL (ID PRODUCTION)
# ==========================================================
BASE62_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

def base62_to_decimal(base62_string: str) -> int:
    if not base62_string:
        return 0

    result = 0
    base = 62

    # équivalent VB : Substring(1)
    base62_string = base62_string[1:]

    for char in base62_string:
        char_value = BASE62_CHARS.find(char)
        if char_value == -1:
            raise ValueError(f"Caractère invalide '{char}' dans la chaîne base62")
        result = result * base + char_value

    return result

# ==========================================================
# ⚙️ CONFIGURATION OPTIMISÉE + SETTINGS GRAPHIQUES
# ==========================================================

IMAGE_PATH = "IMG_7935_2.png"

# ✅ PARAMÈTRES PAR DÉFAUT (modifiables via interface)
NOMBRE_FIDUCIALS = 4  # Sera modifié par le menu Settings
COULEUR_CIRCUIT = (0, 255, 0)  # Sera modifié par le menu Couleurs

# Palette de couleurs disponibles
COULEURS_DISPONIBLES = {
    "Vert": (0, 255, 0),
    "Bleu": (255, 0, 0),
    "Jaune": (0, 255, 255),
    "Rouge": (0, 0, 255),
    "Violet": (255, 0, 255),
    "Cyan": (0, 255, 255),
    "Orange": (0, 165, 255),
    "Rose": (203, 192, 255)
}
COULEUR_DETECTE = (0, 255,255)     # vert
COULEUR_CIRCUIT = (0, 255, 0)  # jaune par défaut
COULEUR_MANQUANT = (0, 0, 255)   # rouge

TAILLE_ETIQUETTE = 80
LARGEUR_FENETRE = 180
HAUTEUR_FENETRE = 180

DECALAGE_X = LARGEUR_FENETRE // 2
DECALAGE_Y = HAUTEUR_FENETRE // 2

TOLERANCE_DOUBLON = 80

TIMEOUT_DECODAGE = 70
FACTEURS_ZOOM = [2]
MAX_WORKERS = 12

print("="*60)
print("🎯 ESPACE RESTANT + COULEURS UNIQUES PAR DÉTECTION")
print("="*60)
print(f"Taille fenêtre          : {LARGEUR_FENETRE} × {HAUTEUR_FENETRE} px")
print(f"Décalage (moitié)       : {DECALAGE_X} × {DECALAGE_Y} px")
print(f"Nombre de fiducials     : {NOMBRE_FIDUCIALS}")
print("="*60)

# ==========================================================
# ✅ INTERFACE GRAPHIQUE COMPLÈTE (MODE + FIDUCIALS + NOMBRE)
# ==========================================================

def interface_validation_complete():
    """Interface graphique COMPLÈTE : mode + fiducials + nombre attendu"""
    
    root = tk.Tk()
    root.title("🎯 CONFIGURATION DU SCAN")
    root.geometry("900x600")
    root.configure(bg='#ECF0F1')
    
    # Variables
    mode_choisi = tk.StringVar(value="")
    choix_fiducials = tk.StringVar(value="")
    nombre_attendu = tk.IntVar(value=0)
    etape_actuelle = tk.StringVar(value="MODE")
    
    # Frame principal
    frame_principal = tk.Frame(root, bg='#ECF0F1')
    frame_principal.pack(fill=tk.BOTH, expand=True)
        
        # ========== ÉTAPE 1 : CHOIX DU MODE ==========
    def afficher_choix_mode():
        for widget in frame_principal.winfo_children():
            widget.destroy()

        titre = tk.Label(frame_principal, text="🎯 ÉTAPE 1/3 : CHOIX DU MODE", 
                         font=('Arial', 26, 'bold'), bg='#ECF0F1', fg='#2C3E50')
        titre.pack(pady=30)

        desc = tk.Label(frame_principal, text="Veuillez choisir le mode de scan :", 
                        font=('Arial', 15), bg='#ECF0F1', fg='#34495E')
        desc.pack(pady=15)

        frame_boutons = tk.Frame(frame_principal, bg='#ECF0F1')
        frame_boutons.pack(pady=40)

        def choisir_mode_1():
            mode_choisi.set("1")
            etape_actuelle.set("NOMBRE")
            afficher_choix_nombre()

        def choisir_mode_2():
            mode_choisi.set("2")
            choix_fiducials.set("NON")
            nombre_attendu.set(0)
            root.quit()

        def ouvrir_settings():
            interface_settings()  # ✅ Ouvre Settings
        # ❌ NE PAS rappeler afficher_choix_mode() !
        # ✅ À la place, mettre à jour UNIQUEMENT le label des paramètres
            update_params_label()

        btn_mode1 = tk.Button(frame_boutons, text="📋 MODE 1\n\nPremier panneau\n(scan complet ~30s)", 
                             command=choisir_mode_1, bg='#3498DB', fg='white',
                             font=('Arial', 12, 'bold'), width=20, height=7,
                             relief=tk.RAISED, bd=6, cursor='hand2')
        btn_mode1.grid(row=0, column=0, padx=15, pady=10)

        btn_mode2 = tk.Button(frame_boutons, text="⚡ MODE 2\n\nPanneaux suivants\n(scan rapide ~5-10s)", 
                             command=choisir_mode_2, bg='#27AE60', fg='white',
                             font=('Arial', 12, 'bold'), width=20, height=7,
                             relief=tk.RAISED, bd=6, cursor='hand2')
        btn_mode2.grid(row=0, column=1, padx=15, pady=10)

        # ✅ BOUTON SETTINGS
        btn_settings = tk.Button(frame_principal, text="⚙️ PARAMÈTRES", 
                                command=ouvrir_settings, bg='#95A5A6', fg='white',
                                font=('Arial', 12, 'bold'), width=25, height=2,
                                relief=tk.RAISED, bd=4, cursor='hand2')
        btn_settings.pack(pady=20)
        
        
        # ✅ Affichage des paramètres actuels (DYNAMIQUE)
        def get_couleur_nom():
            """Trouve le nom de la couleur actuelle"""
            for nom, bgr in COULEURS_DISPONIBLES.items():
                if bgr == COULEUR_CIRCUIT:
                    return nom
            return "Vert"  # Par défaut

        info_params = tk.Label(frame_principal, 
                              text=f"Paramètres actuels : {NOMBRE_FIDUCIALS} fiducials | "
                                   f"Couleur : {get_couleur_nom()}", 
                              font=('Arial', 10), bg='#ECF0F1', fg='#7F8C8D')
        info_params.pack(pady=5)

        # ✅ FONCTION POUR METTRE À JOUR LE LABEL (sans recréer l'interface)
        def update_params_label():
            """Met à jour uniquement le texte du label des paramètres"""
            info_params.config(
                text=f"Paramètres actuels : {NOMBRE_FIDUCIALS} fiducials | "
                     f"Couleur : {get_couleur_nom()}"
            )

    # ========== ÉTAPE 2 : NOMBRE DE DATAMATRIX ATTENDU ==========
    def afficher_choix_nombre():
        for widget in frame_principal.winfo_children():
            widget.destroy()
        
        titre = tk.Label(frame_principal, text="🎯 ÉTAPE 2/3 : NOMBRE DE DATAMATRIX", 
                         font=('Arial', 26, 'bold'), bg='#ECF0F1', fg='#2C3E50')
        titre.pack(pady=30)
        
        desc = tk.Label(frame_principal, text="Combien de DataMatrix attendez-vous sur ce panneau ?", 
                        font=('Arial', 15), bg='#ECF0F1', fg='#34495E')
        desc.pack(pady=15)
        
        # Frame pour l'entrée
        frame_entree = tk.Frame(frame_principal, bg='#ECF0F1')
        frame_entree.pack(pady=30)
        
        tk.Label(frame_entree, text="Nombre d'étiquettes :", 
                font=('Arial', 14, 'bold'), bg='#ECF0F1', fg='#2C3E50').pack(side=tk.LEFT, padx=10)
        
        entry_nombre = tk.Entry(frame_entree, font=('Arial', 18), width=8, 
                               justify='center', relief=tk.SOLID, bd=3)
        entry_nombre.pack(side=tk.LEFT, padx=10)
        entry_nombre.insert(0, "20")  # Valeur par défaut
        entry_nombre.focus()
        
        error_label = tk.Label(frame_principal, text="", 
                              font=('Arial', 12), bg='#ECF0F1', fg='#E74C3C')
        error_label.pack(pady=5)
        
        # Suggestions rapides
        frame_suggestions = tk.Frame(frame_principal, bg='#ECF0F1')
        frame_suggestions.pack(pady=20)
        
        tk.Label(frame_suggestions, text="Suggestions rapides :", 
                font=('Arial', 12), bg='#ECF0F1', fg='#7F8C8D').pack()
        
        frame_boutons_rapides = tk.Frame(frame_principal, bg='#ECF0F1')
        frame_boutons_rapides.pack(pady=10)
        
        def suggerer(valeur):
            entry_nombre.delete(0, tk.END)
            entry_nombre.insert(0, str(valeur))
        
        for val in [3, 4, 5, 10, 12, 20, 24, 25]:
            btn = tk.Button(frame_boutons_rapides, text=str(val), 
                           command=lambda v=val: suggerer(v),
                           bg='#95A5A6', fg='white', font=('Arial', 11, 'bold'),
                           width=6, height=2, cursor='hand2')
            btn.pack(side=tk.LEFT, padx=5)
        
        def valider_nombre():
            try:
                nb = int(entry_nombre.get())
                if nb <= 0:
                    error_label.config(text="⚠️ Le nombre doit être supérieur à 0")
                    return
                if nb > 200:
                    error_label.config(text="⚠️ Le nombre semble trop élevé (max 200)")
                    return
                
                nombre_attendu.set(nb)
                etape_actuelle.set("FIDUCIALS")
                afficher_choix_fiducials()
                
            except ValueError:
                error_label.config(text="⚠️ Veuillez entrer un nombre valide")
        
        # Bouton Valider
        btn_valider = tk.Button(frame_principal, text="✅ VALIDER", 
                               command=valider_nombre, bg='#27AE60', fg='white',
                               font=('Arial', 14, 'bold'), width=20, height=2,
                               relief=tk.RAISED, bd=5, cursor='hand2')
        btn_valider.pack(pady=30)
        
        # Bind Enter key
        entry_nombre.bind('<Return>', lambda e: valider_nombre())
    
    # ========== ÉTAPE 3 : CHOIX FIDUCIALS ==========
    def afficher_choix_fiducials():
        for widget in frame_principal.winfo_children():
            widget.destroy()
        
        titre = tk.Label(frame_principal, text="🎯 ÉTAPE 3/3 : FIDUCIALS", 
                         font=('Arial', 26, 'bold'), bg='#ECF0F1', fg='#2C3E50')
        titre.pack(pady=40)
        
        desc = tk.Label(frame_principal, text="Voulez-vous définir les fiducials graphiquement ?", 
                        font=('Arial', 15), bg='#ECF0F1', fg='#34495E')
        desc.pack(pady=15)
        
        frame_boutons = tk.Frame(frame_principal, bg='#ECF0F1')
        frame_boutons.pack(pady=50)
        
        def choisir_oui():
            choix_fiducials.set("OUI")
            root.quit()
        
        def choisir_non():
            choix_fiducials.set("NON")
            root.quit()
        
        btn_oui = tk.Button(frame_boutons, text="✅ OUI\n\nDéfinir manuellement\nles fiducials", 
                           command=choisir_oui, bg='#27AE60', fg='white',
                           font=('Arial', 13, 'bold'), width=20, height=8,
                           relief=tk.RAISED, bd=6, cursor='hand2')
        btn_oui.pack(side=tk.LEFT, padx=25)
        
        btn_non = tk.Button(frame_boutons, text="❌ NON\n\nSans fiducials", 
                           command=choisir_non, bg='#E74C3C', fg='white',
                           font=('Arial', 13, 'bold'), width=20, height=8,
                           relief=tk.RAISED, bd=6, cursor='hand2')
        btn_non.pack(side=tk.LEFT, padx=25)
    
    afficher_choix_mode()
    
    root.mainloop()
    try:
        root.destroy()
    except:
        pass
    
    return mode_choisi.get(), choix_fiducials.get(), nombre_attendu.get()

# ==========================================================
# ✅ INTERFACE SETTINGS (FIDUCIALS + COULEURS)
# ==========================================================

def interface_settings():
    """Interface graphique pour configurer les settings"""
    
    global NOMBRE_FIDUCIALS, COULEUR_CIRCUIT
    
    root = tk.Tk()
    root.title("⚙️ PARAMÈTRES")
    root.geometry("800x600")
    root.configure(bg='#ECF0F1')
    
    # Variables
    nb_fiducials = tk.IntVar(value=NOMBRE_FIDUCIALS)
    couleur_choisie = tk.StringVar(value="Vert")
    
    # Trouver la couleur actuelle
    for nom, bgr in COULEURS_DISPONIBLES.items():
        if bgr == COULEUR_CIRCUIT:
            couleur_choisie.set(nom)
            break
    
    # Frame principal
    frame_principal = tk.Frame(root, bg='#ECF0F1')
    frame_principal.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
    
    # ========== TITRE ==========
    tk.Label(frame_principal, text="⚙️ PARAMÈTRES DE SCAN", 
             font=('Arial', 24, 'bold'), bg='#ECF0F1', fg='#2C3E50').pack(pady=20)
    
    # ========== SECTION FIDUCIALS ==========
    frame_fiducials = tk.LabelFrame(frame_principal, text="📍 Nombre de Fiducials", 
                                    font=('Arial', 14, 'bold'), bg='#ECF0F1', 
                                    fg='#2C3E50', padx=20, pady=15)
    frame_fiducials.pack(fill=tk.X, pady=15)
    
    tk.Label(frame_fiducials, text="Choisissez le nombre de fiducials pour votre circuit :", 
             font=('Arial', 12), bg='#ECF0F1', fg='#34495E').pack(pady=10)
    
    frame_radio = tk.Frame(frame_fiducials, bg='#ECF0F1')
    frame_radio.pack(pady=10)
    
    tk.Radiobutton(frame_radio, text="2 Fiducials (Gauche/Droite)", 
                   variable=nb_fiducials, value=2, 
                   font=('Arial', 12), bg='#ECF0F1', fg='#2C3E50',
                   selectcolor='#3498DB', cursor='hand2').pack(anchor=tk.W, pady=5)
    
    tk.Radiobutton(frame_radio, text="4 Fiducials (Coins)", 
                   variable=nb_fiducials, value=4, 
                   font=('Arial', 12), bg='#ECF0F1', fg='#2C3E50',
                   selectcolor='#3498DB', cursor='hand2').pack(anchor=tk.W, pady=5)
    
    # ========== SECTION COULEURS ==========
    frame_couleurs = tk.LabelFrame(frame_principal, text="🎨 Couleur des Fenêtres", 
                                   font=('Arial', 14, 'bold'), bg='#ECF0F1', 
                                   fg='#2C3E50', padx=20, pady=15)
    frame_couleurs.pack(fill=tk.X, pady=15)
    
    tk.Label(frame_couleurs, text="Choisissez la couleur des cadres de détection :", 
             font=('Arial', 12), bg='#ECF0F1', fg='#34495E').pack(pady=10)
    
    frame_couleurs_grille = tk.Frame(frame_couleurs, bg='#ECF0F1')
    frame_couleurs_grille.pack(pady=10)
    
    # Aperçu de la couleur sélectionnée
    canvas_preview = tk.Canvas(frame_couleurs, width=200, height=100, bg='white', 
                               highlightthickness=2, highlightbackground='#BDC3C7')
    canvas_preview.pack(pady=10)
    
    def update_preview():
        couleur_nom = couleur_choisie.get()
        bgr = COULEURS_DISPONIBLES[couleur_nom]
        # Convertir BGR en RGB pour Tkinter
        rgb = f'#{bgr[2]:02x}{bgr[1]:02x}{bgr[0]:02x}'
        canvas_preview.delete("all")
        canvas_preview.create_rectangle(20, 20, 180, 80, outline=rgb, width=5)
        canvas_preview.create_text(100, 50, text=couleur_nom, 
                                  font=('Arial', 16, 'bold'), fill=rgb)
    
    # Grille de boutons couleurs
    row, col = 0, 0
    for nom_couleur in COULEURS_DISPONIBLES.keys():
        btn = tk.Radiobutton(frame_couleurs_grille, text=nom_couleur, 
                            variable=couleur_choisie, value=nom_couleur,
                            font=('Arial', 11), bg='#ECF0F1', fg='#2C3E50',
                            selectcolor='#3498DB', cursor='hand2',
                            command=update_preview)
        btn.grid(row=row, column=col, sticky='w', padx=10, pady=5)
        col += 1
        if col > 3:
            col = 0
            row += 1
    
    update_preview()  # Aperçu initial
    
    # ========== BOUTONS ==========
    frame_boutons = tk.Frame(frame_principal, bg='#ECF0F1')
    frame_boutons.pack(pady=30)
    
    def valider():
        global NOMBRE_FIDUCIALS, COULEUR_CIRCUIT
        NOMBRE_FIDUCIALS = nb_fiducials.get()
        COULEUR_CIRCUIT = COULEURS_DISPONIBLES[couleur_choisie.get()]
    
        # ✅ Message de confirmation
        messagebox.showinfo("✅ Paramètres Sauvegardés", 
                           f"Fiducials : {NOMBRE_FIDUCIALS}\n"
                           f"Couleur : {couleur_choisie.get()}\n\n"
                           f"Retour à la configuration du scan...")
        root.destroy()

    def annuler():
        root.destroy()
    
    tk.Button(frame_boutons, text="✅ SAUVEGARDER", command=valider,
              bg='#27AE60', fg='white', font=('Arial', 13, 'bold'),
              width=18, height=2, cursor='hand2', relief=tk.RAISED, bd=4).pack(side=tk.LEFT, padx=15)
    
    tk.Button(frame_boutons, text="❌ ANNULER", command=annuler,
              bg='#E74C3C', fg='white', font=('Arial', 13, 'bold'),
              width=18, height=2, cursor='hand2', relief=tk.RAISED, bd=4).pack(side=tk.LEFT, padx=15)
    
    root.mainloop()
    
# ==========================================================
# ✅ INTERFACE POUR CLIQUER SUR LES FIDUCIALS
# ==========================================================

def interface_cliquer_fiducials(img, nombre_fiducials=4):
    """Cliquer directement sur les fiducials - MÉTHODE ROBUSTE"""
    
    fiducials_cliques = []
    
    root = tk.Tk()
    root.title("🎯 DÉFINIR LES FIDUCIALS")
    root.geometry("1200x800")
    root.configure(bg='#2C3E50')
    
    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    img_pil = Image.fromarray(img_rgb)
    
    max_width, max_height = 1100, 650
    ratio = min(max_width/img_pil.width, max_height/img_pil.height)
    new_size = (int(img_pil.width * ratio), int(img_pil.height * ratio))
    img_display = img_pil.resize(new_size, Image.Resampling.LANCZOS)
    
    photo = ImageTk.PhotoImage(img_display)
    
    canvas = tk.Canvas(root, width=new_size[0], height=new_size[1], bg='#34495E', 
                      highlightthickness=2, highlightbackground='#27AE60')
    canvas.pack(pady=15)
    canvas.create_image(0, 0, anchor=tk.NW, image=photo)
    
    if nombre_fiducials == 2:
        instructions = [
            "🎯 Cliquez sur F1 (Gauche) ⬅️",
            "🎯 Cliquez sur F2 (Droit) ➡️"
        ]
        noms = ['F1-Gauche', 'F2-Droit']
    else:
        instructions = [
            "🎯 Cliquez sur F1 (Haut-Gauche) ↖️",
            "🎯 Cliquez sur F2 (Haut-Droit) ↗️",
            "🎯 Cliquez sur F3 (Bas-Gauche) ↙️",
            "🎯 Cliquez sur F4 (Bas-Droit) ↘️"
        ]
        noms = ['F1-HautGauche', 'F2-HautDroit', 'F3-BasGauche', 'F4-BasDroit']
    
    instruction = tk.Label(root, text=instructions[0], 
                          font=('Arial', 18, 'bold'), bg='#F39C12', fg='white', pady=12)
    instruction.pack(fill=tk.X)
    
    info_label = tk.Label(root, text=f"Fiducials définis : 0/{nombre_fiducials}", 
                         font=('Arial', 12), bg='#2C3E50', fg='white')
    info_label.pack(pady=8)
    
    def on_click(event):
        if len(fiducials_cliques) == nombre_fiducials:
            root.quit()

            return
        
        x_reel = int(event.x / ratio)
        y_reel = int(event.y / ratio)
        
        rayon = 25
        canvas.create_oval(event.x-rayon, event.y-rayon, event.x+rayon, event.y+rayon,
                          outline='#27AE60', width=6, tags='fiducial')
        canvas.create_oval(event.x-6, event.y-6, event.x+6, event.y+6,
                          fill='#27AE60', outline='white', width=2, tags='fiducial')
        canvas.create_text(event.x, event.y-40, text=f"F{len(fiducials_cliques)+1}",
                          fill='#27AE60', font=('Arial', 22, 'bold'), tags='fiducial')
        
        fiducials_cliques.append({'x': x_reel, 'y': y_reel})
        info_label.config(text=f"Fiducials définis : {len(fiducials_cliques)}/{nombre_fiducials}")
        
        if len(fiducials_cliques) < nombre_fiducials:
            instruction.config(text=instructions[len(fiducials_cliques)])
        else:
            instruction.config(text="✅ Tous les fiducials définis avec succès !", bg='#27AE60')
            root.after(1500, root.quit)
    
    def annuler():
        fiducials_cliques.clear()
        root.quit()
    
    btn_annuler = tk.Button(root, text="❌ Annuler", command=annuler,
                           bg='#E74C3C', fg='white', font=('Arial', 12, 'bold'),
                           width=15, height=2, cursor='hand2')
    btn_annuler.pack(pady=10)
    
    canvas.bind("<Button-1>", on_click)
    root.mainloop()
    try:
        root.destroy()
    except:
        pass
    
    if len(fiducials_cliques) == nombre_fiducials:
        return [
            {'x': fiducials_cliques[i]['x'], 'y': fiducials_cliques[i]['y'], 'nom': noms[i]}
            for i in range(nombre_fiducials)
        ]
    return fiducials_cliques

# ✅ INTERFACE GRAPHIQUE DÉPANNALISATION
# ==========================================================

def interface_depannalisation():
    """
    Interface dépannalisation
    AJOUT :
    - Demande ordre de production (scan ou saisie)
    - Conversion Base62 → ID production
    Le reste (GEP, user, ouvrir/fermer session) est INCHANGÉ
    """

    resultat = {
        'production_id': '',
        'user_code': ''
    }

    root2 = tk.Tk()
    root2.title("🔐 IDENTIFICATION DÉPANNALISATION")
    root2.geometry("750x520")
    root2.configure(bg='#ECF0F1')

    valide = tk.BooleanVar(value=False)

    # ================= TITRE =================
    tk.Label(
        root2,
        text="🔐 IDENTIFICATION DÉPANNALISATION",
        font=('Arial', 20, 'bold'),
        bg='#ECF0F1',
        fg='#2C3E50'
    ).pack(pady=20)

    frame_fields = tk.Frame(root2, bg='#ECF0F1')
    frame_fields.pack(pady=20)

    # ================= ORDRE DE PRODUCTION =================
    tk.Label(
        frame_fields,
        text="Ordre de production (scan ou saisie) :",
        font=('Arial', 12, 'bold'),
        bg='#ECF0F1',
        fg='#2C3E50'
    ).grid(row=0, column=0, sticky='e', padx=10, pady=15)

    entry_prod = tk.Entry(
        frame_fields,
        font=('Arial', 14),
        width=22,
        relief=tk.SOLID,
        bd=2
    )
    entry_prod.grid(row=0, column=1, padx=10, pady=15)
    entry_prod.focus()

    # ✅ FRAME POUR ID PRODUCTION AVEC FOND COLORÉ
    frame_id_prod = tk.Frame(frame_fields, bg='#D5F4E6', bd=3, relief=tk.RIDGE)
    frame_id_prod.grid(row=1, column=0, columnspan=2, pady=10, padx=10, sticky='ew')

    label_prod_calcule = tk.Label(
        frame_id_prod,
        text="",
        font=('Arial', 14, 'bold'),
        bg='#D5F4E6',
        fg='#27AE60',
        pady=8
    )
    label_prod_calcule.pack(fill=tk.X)

    # ================= CODE UTILISATEUR =================
    tk.Label(
        frame_fields,
        text="Code utilisateur :",
        font=('Arial', 12, 'bold'),
        bg='#ECF0F1',
        fg='#2C3E50'
    ).grid(row=2, column=0, sticky='e', padx=10, pady=15)

    entry_user = tk.Entry(
        frame_fields,
        font=('Arial', 14),
        width=22,
        relief=tk.SOLID,
        bd=2
    )
    entry_user.grid(row=2, column=1, padx=10, pady=15)

    error_label = tk.Label(
        root2,
        text="",
        font=('Arial', 11),
        bg='#ECF0F1',
        fg='#E74C3C'
    )
    error_label.pack(pady=5)

    # ================= VALIDATION =================
    def valider():
        prod = entry_prod.get().strip()
        user = entry_user.get().strip()

        if not prod or not user:
            error_label.config(text="⚠️ Tous les champs sont obligatoires")
            return

        # ===== Conversion Base62 → Décimal =====
        try:
            production_id_calcule = base62_to_decimal(prod)
            resultat['production_id'] = str(production_id_calcule)
            # ✅ AFFICHAGE GRAPHIQUE AMÉLIORÉ
            label_prod_calcule.config(
                text=f"🏭 ID PRODUCTION : {production_id_calcule}",
                font=('Arial', 16, 'bold'),
                fg='#27AE60',
                bg='#D5F4E6'
           )
        except Exception:
            resultat['production_id'] = prod
            label_prod_calcule.config(
                text=f"ID production : {prod}"
            )

        resultat['user_code'] = user
        valide.set(True)
        root2.quit()

    btn_valider = tk.Button(
        root2,
        text="✅ VALIDER",
        command=valider,
        bg='#27AE60',
        fg='white',
        font=('Arial', 13, 'bold'),
        width=18,
        height=2,
        cursor='hand2',
        relief=tk.RAISED,
        bd=4
    )
    btn_valider.pack(pady=30)

    entry_prod.bind('<Return>', lambda e: valider())
    entry_user.bind('<Return>', lambda e: valider())

    root2.mainloop()
    try:
        root2.destroy()
    except:
        pass

    if not valide.get():
        return None
    def demander_fermeture():
        return messagebox.askyesno(
            "Fermeture de session",
            "Voulez-vous fermer la session GEP ?"
    )

    resultat['demander_fermeture'] = demander_fermeture
    return resultat

# ==========================================================
# FIN INTERFACE DÉPANNALISATION
# ==========================================================

def interface_settings():
    global COULEUR_CIRCUIT, NOMBRE_FIDUCIALS

    root = tk.Tk()
    root.title("⚙️ Paramètres")

    couleur_temp = COULEUR_CIRCUIT
    fiducials_temp = NOMBRE_FIDUCIALS

    # ---------- COULEURS ----------
    tk.Label(root, text="Couleur des fenêtres", font=("Arial", 12, "bold")).pack(pady=10)

    couleurs = {
        "Jaune": (0, 255, 255),
        "Rose": (255, 0, 255),
        "Vert": (0, 255, 0),
        "Bleu": (255, 0, 0),
        "Rouge": (0, 0, 255)
    }

    def choisir_couleur(c):
        nonlocal couleur_temp
        couleur_temp = c

    for nom, val in couleurs.items():
        tk.Button(root,
                  text=nom,
                  width=15,
                  command=lambda v=val: choisir_couleur(v)).pack(pady=2)

    # ---------- FIDUCIALS ----------
    tk.Label(root, text="Nombre de fiducials", font=("Arial", 12, "bold")).pack(pady=10)

    var_fid = tk.IntVar(value=NOMBRE_FIDUCIALS)

    tk.Radiobutton(root, text="2 fiducials (rapide)", variable=var_fid, value=2).pack()
    tk.Radiobutton(root, text="4 fiducials (précis)", variable=var_fid, value=4).pack()

    # ---------- VALIDATION ----------
    def valider():
        global COULEUR_CIRCUIT, NOMBRE_FIDUCIALS
        COULEUR_CIRCUIT = couleur_temp
        NOMBRE_FIDUCIALS = var_fid.get()
        root.destroy()

    tk.Button(root,
              text="✅ VALIDER",
              font=("Arial", 11, "bold"),
              command=valider).pack(pady=15)

    root.mainloop()

# ==========================================================
# ✅ INTERFACE VALIDATION AVEC IMAGES (MODE 2) + CLIC (MODE 1)
# ==========================================================

def afficher_interface_validation(img, detections_uniques, fiducials, nombre_attendu, 
                                   numeros_manquants, fiducials_manquants, positions_manquantes,
                                   mode_scan="1"):
    """Interface graphique de validation avec images des DataMatrix manquants (Mode 2)"""
    
    root = tk.Tk()
    root.title("🔍 VALIDATION DU SCAN")
    root.geometry("1800x950")
    root.configure(bg='#ECF0F1')
    
    action_choisie = tk.StringVar(value="")
    datamatrix_ajoutes = []
    
    frame_principal = tk.Frame(root, bg='#ECF0F1')
    frame_principal.pack(fill=tk.BOTH, expand=True)
    
    # ========== GAUCHE : IMAGE + BOUTONS ==========
    frame_gauche = tk.Frame(frame_principal, bg='#2C3E50')
    frame_gauche.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10)
    
    img_display = img.copy()
    
    # Dessiner les fiducials
    for f in fiducials:
        couleur = COULEUR_CIRCUIT if f['nom'] not in fiducials_manquants else (0, 0, 255)
        cv2.circle(img_display, (f['x'], f['y']), 30, couleur, 6)
        cv2.circle(img_display, (f['x'], f['y']), 5, couleur, -1)
        label = f['nom'].split('-')[0]
        cv2.putText(img_display, label, (f['x']+40, f['y']-40), 
                   cv2.FONT_HERSHEY_SIMPLEX, 1.5, couleur, 4)
    
    # ✅ DESSINER LES DATAMATRIX AVEC NUMÉROTATION (1 à 20)
    # Trier par position physique (haut→bas, gauche→droite)
    dm_tries_pour_image = sorted(detections_uniques.items(), 
                                 key=lambda item: (item[1][1], item[1][0]))

    for idx_pos, (numero, (x, y, ligne, col)) in enumerate(dm_tries_pour_image, 1):
        cv2.rectangle(img_display, (x, y), 
                     (x + LARGEUR_FENETRE, y + HAUTEUR_FENETRE), 
                     COULEUR_CIRCUIT, 4)
    
        # ✅ NUMÉRO DE POSITION (1, 2, 3...) en GROS en haut à gauche
        cv2.putText(img_display, str(idx_pos), (x + 10, y + 40),
                   cv2.FONT_HERSHEY_SIMPLEX, 1.2, COULEUR_CIRCUIT, 3)
    
        # Numéro de série en petit en bas
        cv2.putText(img_display, numero[-4:], (x + 10, y + HAUTEUR_FENETRE - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, COULEUR_CIRCUIT, 1)
    
    # Convertir et afficher l'image
    img_rgb = cv2.cvtColor(img_display, cv2.COLOR_BGR2RGB)
    img_pil = Image.fromarray(img_rgb)
    
    max_width = 800
    ratio = max_width / img_pil.width
    new_size = (max_width, int(img_pil.height * ratio))
    img_pil_resized = img_pil.resize(new_size, Image.Resampling.LANCZOS)
    
    photo = ImageTk.PhotoImage(img_pil_resized)
    
    canvas = tk.Canvas(frame_gauche, width=new_size[0], height=new_size[1], bg='#2C3E50')
    canvas.pack(pady=10)
    canvas.create_image(0, 0, anchor=tk.NW, image=photo)
    canvas.image = photo
    
    # Mode ajout manuel (SEULEMENT MODE 1)
    mode_ajout = tk.BooleanVar(value=False)
    
    def on_canvas_click(event):
        if not mode_ajout.get():
            return
        
        x_reel = int(event.x / ratio)
        y_reel = int(event.y / ratio)
        
        # ✅ CHERCHER LE NUMÉRO DE SÉRIE À CET ENDROIT
        numero_trouve = None
        x1 = max(0, int(x_reel - LARGEUR_FENETRE // 2))
        y1 = max(0, int(y_reel - HAUTEUR_FENETRE // 2))
        x2 = min(img.shape[1], int(x_reel + LARGEUR_FENETRE // 2))
        y2 = min(img.shape[0], int(y_reel + HAUTEUR_FENETRE // 2))
        
        region_cliquee = img[y1:y2, x1:x2]
        
        if region_cliquee.size > 0:
            try:
                resultats = decode(region_cliquee, timeout=100, max_count=1)
                if resultats:
                    data = resultats[0].data.decode('utf-8')
                    match = re.search(r'([a-z]\d{7})', data, re.IGNORECASE)
                    if match:
                        numero_trouve = match.group(1).lower()
            except:
                pass
        
        # Dessiner croix rouge
        taille_croix = 30
        canvas.create_line(event.x - taille_croix, event.y, event.x + taille_croix, event.y,
                          fill='red', width=4, tags='ajout_manuel')
        canvas.create_line(event.x, event.y - taille_croix, event.x, event.y + taille_croix,
                          fill='red', width=4, tags='ajout_manuel')
        
        # ✅ AFFICHER LE NUMÉRO TROUVÉ
        if numero_trouve:
            canvas.create_text(event.x, event.y + 45, text=numero_trouve,
                              fill='red', font=('Arial', 12, 'bold'), tags='ajout_manuel')
            
            messagebox.showinfo("DataMatrix détecté", 
                              f"✅ DataMatrix trouvé :\n\n{numero_trouve}\n\nPosition : ({x_reel}, {y_reel})")
        else:
            canvas.create_text(event.x, event.y + 45, text="???",
                              fill='red', font=('Arial', 12, 'bold'), tags='ajout_manuel')
            
            messagebox.showwarning("DataMatrix non détecté", 
                                 f"❌ Impossible de décoder le DataMatrix à cette position.\n\n"
                                 f"Position cliquée : ({x_reel}, {y_reel})")
        
        datamatrix_ajoutes.append({
            'x': x_reel, 
            'y': y_reel, 
            'numero': numero_trouve if numero_trouve else '???'
        })
        
        nb_total = len(detections_uniques) + len(datamatrix_ajoutes)
        if 'label_ajout_info' in locals():
            label_ajout_info.config(text=f"✅ {len(datamatrix_ajoutes)} ajouté(s)\nTotal : {nb_total}/{nombre_attendu}")
        
        actualiser_tableau()
    
    canvas.bind("<Button-1>", on_canvas_click)
    
    # ✅ BOUTONS RÉDUITS
    frame_boutons = tk.Frame(frame_gauche, bg='#2C3E50')
    frame_boutons.pack(pady=15)
    
    def valider():
        action_choisie.set("VALIDER")
        root.quit()
    
    def refaire():
        action_choisie.set("REFAIRE")
        root.quit()
    
    def ajuster():
        action_choisie.set("AJUSTER")
        root.quit()
    
    btn_valider = tk.Button(frame_boutons, text="✅ VALIDER", 
                           command=valider, bg='#27AE60', fg='white',
                           font=('Arial', 10, 'bold'), width=11, height=2,
                           relief=tk.RAISED, bd=3, cursor='hand2')
    btn_valider.grid(row=0, column=0, padx=5, pady=3)
    
    # ✅ DÉSACTIVER VALIDER si DataMatrix manquants en Mode 2
    nb_total_avec_manuels = len(detections_uniques) + len(datamatrix_ajoutes)
    
    if mode_scan == "2" and nb_total_avec_manuels < nombre_attendu:
        btn_valider.config(state='disabled', bg='#95A5A6', cursor='arrow')
        print(f"⚠️  Bouton VALIDER désactivé : {nb_total_avec_manuels}/{nombre_attendu} détectés")
    
    btn_refaire = tk.Button(frame_boutons, text="🔄 REFAIRE", 
                           command=refaire, bg='#3498DB', fg='white',
                           font=('Arial', 10, 'bold'), width=11, height=2,
                           relief=tk.RAISED, bd=3, cursor='hand2')
    btn_refaire.grid(row=0, column=1, padx=5, pady=3)
    
    btn_ajuster = tk.Button(frame_boutons, text="🔧 AJUSTER", 
                           command=ajuster, bg='#F39C12', fg='white',
                           font=('Arial', 10, 'bold'), width=11, height=2,
                           relief=tk.RAISED, bd=3, cursor='hand2')
    btn_ajuster.grid(row=0, column=2, padx=5, pady=3)
    
    # ========== DROITE : RÉSULTATS + TABLEAU ==========
    frame_droite = tk.Frame(frame_principal, bg='#ECF0F1', width=900)
    frame_droite.pack(side=tk.RIGHT, fill=tk.BOTH, padx=10, pady=10)
    
    titre = tk.Label(frame_droite, text="📊 RÉSULTATS DU SCAN", 
                     font=('Arial', 18, 'bold'), bg='#ECF0F1', fg='#2C3E50')
    titre.pack(pady=8)
    
    # Résultat principal
    nb_total_avec_manuels = len(detections_uniques) + len(datamatrix_ajoutes)
    
    if nb_total_avec_manuels == nombre_attendu:
        resultat_text = f"✅ SUCCÈS - {nb_total_avec_manuels}/{nombre_attendu} DataMatrix"
        couleur = '#27AE60'
    else:
        resultat_text = f"⚠️ ATTENTION - {nb_total_avec_manuels}/{nombre_attendu} DataMatrix"
        couleur = '#E74C3C'
    
    label_resultat = tk.Label(frame_droite, text=resultat_text, 
                             font=('Arial', 14, 'bold'), bg=couleur, fg='white',
                             pady=10, relief=tk.RAISED, bd=4)
    label_resultat.pack(fill=tk.X, padx=15, pady=6)
    
    # Fiducials
    frame_fid = tk.Frame(frame_droite, bg='#ECF0F1')
    frame_fid.pack(fill=tk.X, padx=15, pady=4)
    
    if fiducials_manquants:
        fid_text = f"❌ Fiducials manquants: " + ", ".join(fiducials_manquants)
        label_fid = tk.Label(frame_fid, text=fid_text, 
                            font=('Arial', 8), bg='#E74C3C', fg='white', 
                            pady=5, relief=tk.SOLID, bd=2)
        label_fid.pack(fill=tk.X)
    else:
        label_fid = tk.Label(frame_fid, text="✅ Tous les fiducials OK", 
                            font=('Arial', 9, 'bold'), bg='#27AE60', fg='white', 
                            pady=5, relief=tk.SOLID, bd=2)
        label_fid.pack(fill=tk.X)
    
    # ✅ TABLEAU DES DATAMATRIX DÉTECTÉS
    frame_tableau = tk.Frame(frame_droite, bg='white', bd=2, relief=tk.SOLID)
    frame_tableau.pack(fill=tk.BOTH, expand=False, padx=15, pady=6)
    
    tk.Label(frame_tableau, text="📋 DATAMATRIX DÉTECTÉS", 
            font=('Arial', 11, 'bold'), bg='#3498DB', fg='white', pady=6).pack(fill=tk.X)
    
    from tkinter import ttk
    
    canvas_tableau = tk.Canvas(frame_tableau, bg='white', highlightthickness=0, height=200)
    scrollbar = ttk.Scrollbar(frame_tableau, orient="vertical", command=canvas_tableau.yview)
    scrollable_frame = tk.Frame(canvas_tableau, bg='white')
    
    scrollable_frame.bind(
        "<Configure>",
        lambda e: canvas_tableau.configure(scrollregion=canvas_tableau.bbox("all"))
    )
    
    canvas_tableau.create_window((0, 0), window=scrollable_frame, anchor="nw")
    canvas_tableau.configure(yscrollcommand=scrollbar.set)
    
    canvas_tableau.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    
    # En-tête du tableau
    header_frame = tk.Frame(scrollable_frame, bg='#34495E')
    header_frame.pack(fill=tk.X, padx=2, pady=2)
    
    tk.Label(header_frame, text="N°", font=('Arial', 8, 'bold'), bg='#34495E', fg='white',
            width=4, anchor='center').pack(side=tk.LEFT, padx=1)
    tk.Label(header_frame, text="DataMatrix", font=('Arial', 8, 'bold'), bg='#34495E', fg='white',
            width=10, anchor='center').pack(side=tk.LEFT, padx=1)
    tk.Label(header_frame, text="Position", font=('Arial', 8, 'bold'), bg='#34495E', fg='white',
            width=12, anchor='center').pack(side=tk.LEFT, padx=1)
    tk.Label(header_frame, text="Grille", font=('Arial', 8, 'bold'), bg='#34495E', fg='white',
            width=8, anchor='center').pack(side=tk.LEFT, padx=1)
    tk.Label(header_frame, text="Statut", font=('Arial', 8, 'bold'), bg='#34495E', fg='white',
            width=8, anchor='center').pack(side=tk.LEFT, padx=1)
    
    # Liste des DataMatrix
    liste_datamatrix_frame = tk.Frame(scrollable_frame, bg='white')
    liste_datamatrix_frame.pack(fill=tk.BOTH, expand=True)
    
    def actualiser_tableau():
        for widget in liste_datamatrix_frame.winfo_children():
            widget.destroy()
        
        dm_tries = sorted(detections_uniques.items(), 
                         key=lambda item: (item[1][1], item[1][0]))
        
        for i, (numero, (x, y, ligne, col)) in enumerate(dm_tries, 1):
            row_frame = tk.Frame(liste_datamatrix_frame, bg='#ECF9FF' if i % 2 == 0 else 'white',
                                relief=tk.FLAT, bd=1)
            row_frame.pack(fill=tk.X, padx=2, pady=1)
            
            tk.Label(row_frame, text=str(i), font=('Arial', 8), bg=row_frame['bg'],
                    width=4, anchor='center').pack(side=tk.LEFT, padx=1)
            tk.Label(row_frame, text=numero, font=('Arial', 8, 'bold'), bg=row_frame['bg'],
                    width=10, anchor='center', fg='#2C3E50').pack(side=tk.LEFT, padx=1)
            tk.Label(row_frame, text=f"({x},{y})", font=('Arial', 8), bg=row_frame['bg'],
                    width=12, anchor='center').pack(side=tk.LEFT, padx=1)
            tk.Label(row_frame, text=f"L{ligne}C{col}", font=('Arial', 8), bg=row_frame['bg'],
                    width=8, anchor='center').pack(side=tk.LEFT, padx=1)
            tk.Label(row_frame, text="✅ OK", font=('Arial', 8, 'bold'), bg=row_frame['bg'],
                    fg='#27AE60', width=8, anchor='center').pack(side=tk.LEFT, padx=1)
        
        for i, dm in enumerate(datamatrix_ajoutes, len(detections_uniques) + 1):
            row_frame = tk.Frame(liste_datamatrix_frame, bg='#FFF9E6',
                                relief=tk.FLAT, bd=1)
            row_frame.pack(fill=tk.X, padx=2, pady=1)
            
            tk.Label(row_frame, text=str(i), font=('Arial', 8), bg=row_frame['bg'],
                    width=4, anchor='center').pack(side=tk.LEFT, padx=1)
            
            numero_affiche = dm.get('numero', '???')
            couleur_numero = '#27AE60' if numero_affiche != '???' else '#E67E22'
            
            tk.Label(row_frame, text=numero_affiche, font=('Arial', 8, 'bold'), bg=row_frame['bg'],
                    width=10, anchor='center', fg=couleur_numero).pack(side=tk.LEFT, padx=1)
            tk.Label(row_frame, text=f"({dm['x']},{dm['y']})", font=('Arial', 8), bg=row_frame['bg'],
                    width=12, anchor='center').pack(side=tk.LEFT, padx=1)
            tk.Label(row_frame, text="--", font=('Arial', 8), bg=row_frame['bg'],
                    width=8, anchor='center').pack(side=tk.LEFT, padx=1)
            tk.Label(row_frame, text="➕ Manuel", font=('Arial', 8, 'bold'), bg=row_frame['bg'],
                    fg='#E67E22', width=8, anchor='center').pack(side=tk.LEFT, padx=1)
    
    actualiser_tableau()
    
    # ✅ ZONE DATAMATRIX MANQUANTS
    nb_total_avec_manuels = len(detections_uniques) + len(datamatrix_ajoutes)
    
    if nb_total_avec_manuels < nombre_attendu:
        nb_manquants = nombre_attendu - nb_total_avec_manuels
        
        frame_manquants = tk.Frame(frame_droite, bg='#FFF3CD', bd=2, relief=tk.SOLID)
        frame_manquants.pack(fill=tk.BOTH, expand=True, padx=15, pady=6)
        
        tk.Label(frame_manquants, text=f"⚠️ {nb_manquants} DataMatrix manquant(s)", 
                font=('Arial', 11, 'bold'), bg='#FFF3CD', fg='#856404').pack(pady=6)
        
        # ✅ MODE 2 : TOUJOURS AFFICHER (images ou message de succès)
        if mode_scan == "2":
            if numeros_manquants:
                # ✅ Afficher les images des manquants
                canvas_manquants = tk.Canvas(frame_manquants, bg='#FFF3CD', highlightthickness=0)
                scrollbar_manquants = ttk.Scrollbar(frame_manquants, orient="vertical", command=canvas_manquants.yview)
                scrollable_manquants = tk.Frame(canvas_manquants, bg='#FFF3CD')
                
                scrollable_manquants.bind(
                    "<Configure>",
                    lambda e: canvas_manquants.configure(scrollregion=canvas_manquants.bbox("all"))
                )
                
                canvas_manquants.create_window((0, 0), window=scrollable_manquants, anchor="nw")
                canvas_manquants.configure(yscrollcommand=scrollbar_manquants.set)
                
                canvas_manquants.pack(side="left", fill="both", expand=True, padx=5)
                scrollbar_manquants.pack(side="right", fill="y")
                
                # CHERCHER ET AFFICHER LES IMAGES
                h_img, w_img = img.shape[:2]
                positions_toutes = []
                y = 0
                while y + HAUTEUR_FENETRE <= h_img:
                    x = 0
                    while x + LARGEUR_FENETRE <= w_img:
                        positions_toutes.append((x, y))
                        x += DECALAGE_X
                    y += DECALAGE_Y
                
                positions_detectees = [(x, y) for _, (x, y, _, _) in detections_uniques.items()]
                
                for idx, num_manquant in enumerate(numeros_manquants[:5], 1):
                    frame_dm = tk.Frame(scrollable_manquants, bg='white', bd=2, relief=tk.SOLID)
                    frame_dm.pack(fill=tk.X, padx=5, pady=5)
                    
                    tk.Label(frame_dm, text=f"{idx}. {num_manquant}", 
                            font=('Arial', 11, 'bold'), bg='white', fg='#E74C3C').pack(pady=5)
                    
                    image_trouvee = False
                    for x_test, y_test in positions_toutes:
                        est_detecte = any(abs(x_test - x_d) < TOLERANCE_DOUBLON and abs(y_test - y_d) < TOLERANCE_DOUBLON 
                                        for x_d, y_d in positions_detectees)
                        
                        if not est_detecte:
                            x1 = max(0, int(x_test))
                            y1 = max(0, int(y_test))
                            x2 = min(img.shape[1], int(x_test + LARGEUR_FENETRE))
                            y2 = min(img.shape[0], int(y_test + HAUTEUR_FENETRE))
                            
                            region_test = img[y1:y2, x1:x2]
                            
                            if region_test.size > 0:
                                try:
                                    resultats = decode(region_test, timeout=30, max_count=1)
                                    if resultats:
                                        data = resultats[0].data.decode('utf-8')
                                        match = re.search(r'([a-z]\d{7})', data, re.IGNORECASE)
                                        if match and match.group(1).lower() == num_manquant:
                                            img_dm_rgb = cv2.cvtColor(region_test, cv2.COLOR_BGR2RGB)
                                            img_dm_pil = Image.fromarray(img_dm_rgb)
                                            img_dm_pil = img_dm_pil.resize((150, 150), Image.Resampling.LANCZOS)
                                            photo_dm = ImageTk.PhotoImage(img_dm_pil)
                                            
                                            label_img = tk.Label(frame_dm, image=photo_dm, bg='white')
                                            label_img.image = photo_dm
                                            label_img.pack(pady=3)
                                            
                                            tk.Label(frame_dm, text=f"Position : ({x_test}, {y_test})", 
                                                    font=('Arial', 9), bg='white', fg='#7F8C8D').pack(pady=2)
                                            
                                            image_trouvee = True
                                            break
                                except:
                                    pass
                    
                    if not image_trouvee:
                        tk.Label(frame_dm, text="❌ Image non trouvée", 
                                font=('Arial', 10), bg='white', fg='#E74C3C').pack(pady=8)
            else:
                # ✅ Tous trouvés : message de succès
                tk.Label(frame_manquants, text="✅ TOUS LES DATAMATRIX ONT ÉTÉ DÉTECTÉS !",
                        font=('Arial', 14, 'bold'), bg='#27AE60', fg='white',
                        pady=20).pack(pady=30)
                
                tk.Label(frame_manquants, text=f"🎉 {nombre_attendu}/{nombre_attendu} DataMatrix présents",
                        font=('Arial', 12), bg='#FFF3CD', fg='#27AE60').pack(pady=10)
        
        # ✅ MODE 1 : BOUTONS POUR AJOUTER MANUELLEMENT
        else:
            frame_boutons_options = tk.Frame(frame_manquants, bg='#FFF3CD')
            frame_boutons_options.pack(pady=10)
            
            def activer_mode_ajout():
                mode_ajout.set(True)
                btn_ajouter.config(state='disabled', bg='#95A5A6')
                label_instruction.config(text="✋ Cliquez sur l'image pour ajouter les DataMatrix",
                                       fg='#E74C3C', font=('Arial', 10, 'bold'))
            
            def demander_deplacement():
                reponse = messagebox.askyesno(
                    "Ajuster zones",
                    "Voulez-vous ajuster les zones de détection ?\n\n"
                    "Cette action relancera le scan."
                )
                if reponse:
                    action_choisie.set("AJUSTER")
                    root.quit()
            
            btn_ajouter = tk.Button(frame_boutons_options, text="➕ AJOUTER MANUELLEMENT", 
                                   command=activer_mode_ajout, bg='#E67E22', fg='white',
                                   font=('Arial', 10, 'bold'), width=20, height=2,
                                   cursor='hand2', relief=tk.RAISED, bd=3)
            btn_ajouter.pack(side=tk.LEFT, padx=5)
            
            btn_deplacement = tk.Button(frame_boutons_options, text="🔧 AJUSTER ZONES", 
                                        command=demander_deplacement, bg='#9B59B6', fg='white',
                                        font=('Arial', 10, 'bold'), width=18, height=2,
                                        cursor='hand2', relief=tk.RAISED, bd=3)
            btn_deplacement.pack(side=tk.LEFT, padx=5)
            
            label_instruction = tk.Label(frame_manquants, text="", 
                                         font=('Arial', 10), bg='#FFF3CD', fg='#7F8C8D')
            label_instruction.pack(pady=5)
            
            label_ajout_info = tk.Label(frame_manquants, text="", 
                                        font=('Arial', 10, 'bold'), bg='#FFF3CD', fg='#27AE60')
            label_ajout_info.pack(pady=5)
    
    root.mainloop()
    try:
        root.destroy()
    except:
        pass
    
    return action_choisie.get(), datamatrix_ajoutes

# ==========================================================
# ✅ VÉRIFICATION FIDUCIALS SIMPLIFIÉE
# ==========================================================

def verifier_fiducials_visuels(img, fiducials):
    """Vérification simple des coordonnées des fiducials"""
    
    h_img, w_img = img.shape[:2]
    fiducials_manquants = []
    
    print("\n🔍 Vérification des fiducials...")
    
    for f in fiducials:
        x, y = f['x'], f['y']
        nom = f['nom']
        
        if x < 0 or x >= w_img or y < 0 or y >= h_img:
            print(f"  ❌ {nom} : Hors limites ({x}, {y})")
            fiducials_manquants.append(nom)
        else:
            print(f"  ✓ {nom} : Coordonnées valides ({x}, {y})")
    
    return (len(fiducials_manquants) == 0, fiducials_manquants)

# ==========================================================
# ✅ FONCTIONS DE DÉTECTION
# ==========================================================

def calculer_nombre_attendu_datamatrix(detections_uniques, nombre_utilisateur=None):
    """Calcule le nombre attendu : priorité au nombre utilisateur, sinon calcul automatique"""
    
    if nombre_utilisateur and nombre_utilisateur > 0:
        print(f"\n📊 Nombre d'étiquettes défini par l'utilisateur : {nombre_utilisateur} DataMatrix")
        return nombre_utilisateur
    
    if len(detections_uniques) == 0:
        return 0
    
    lignes = set()
    colonnes = set()
    
    for numero, (x, y, ligne, col) in detections_uniques.items():
        lignes.add(ligne)
        colonnes.add(col)
    
    nb_lignes = len(lignes)
    nb_colonnes = len(colonnes)
    nombre_attendu = nb_lignes * nb_colonnes
    
    print(f"\n📊 Grille détectée : {nb_lignes} lignes × {nb_colonnes} colonnes")
    print(f"✓ Nombre attendu calculé automatiquement : {nombre_attendu} DataMatrix")
    
    return nombre_attendu

def detecter_positions_manquantes_grille(detections_uniques):
    if len(detections_uniques) == 0:
        return []
    
    grille = {}
    for numero, (x, y, ligne, col) in detections_uniques.items():
        grille[(ligne, col)] = numero
    
    lignes = sorted(set(pos[0] for pos in grille.keys()))
    colonnes = sorted(set(pos[1] for pos in grille.keys()))
    
    positions_manquantes = []
    for ligne in lignes:
        for col in colonnes:
            if (ligne, col) not in grille:
                positions_manquantes.append((ligne, col))
    
    return positions_manquantes

def detecter_numeros_manquants(detections_uniques):
    if len(detections_uniques) == 0:
        return []
    
    numeros_detectes = sorted(detections_uniques.keys())
    numeros_numeriques = []
    prefixe = None
    
    for num in numeros_detectes:
        match = re.match(r'([a-z])(\d+)', num)
        if match:
            if prefixe is None:
                prefixe = match.group(1)
            numeros_numeriques.append(int(match.group(2)))
    
    if len(numeros_numeriques) == 0:
        return []
    
    num_min = min(numeros_numeriques)
    num_max = max(numeros_numeriques)
    
    numeros_manquants = []
    for i in range(num_min, num_max + 1):
        numero_complet = f"{prefixe}{i}"
        if numero_complet not in detections_uniques:
            numeros_manquants.append(numero_complet)
    
    return numeros_manquants

def generer_couleur_detection(index_detection):
    couleurs_multiples = [
        (0, 255, 0), (255, 0, 0), (0, 0, 255), (255, 255, 0),
        (255, 0, 255), (0, 255, 255), (128, 255, 0), (255, 128, 0),
        (128, 0, 255), (255, 0, 128), (0, 128, 255), (0, 255, 128),
        (200, 200, 0), (200, 0, 200), (0, 200, 200), (100, 255, 100),
        (255, 100, 100), (100, 100, 255), (150, 255, 150), (255, 150, 150),
        (64, 224, 208), (255, 140, 0), (186, 85, 211), (255, 215, 0),
        (0, 191, 255), (50, 205, 50), (220, 20, 60), (138, 43, 226),
        (255, 105, 180), (30, 144, 255)
    ]
    return couleurs_multiples[index_detection % len(couleurs_multiples)]

def generer_matrice_balayage(img_largeur, img_hauteur):
    print("\n" + "="*60)
    print("📐 GÉNÉRATION DE LA MATRICE DE BALAYAGE")
    print("="*60)
    
    positions = []
    y = 0
    ligne_num = 1
    
    while y + HAUTEUR_FENETRE <= img_hauteur:
        x = 0
        col_num = 1
        
        while x + LARGEUR_FENETRE <= img_largeur:
            positions.append((x, y, ligne_num, col_num))
            x += DECALAGE_X
            col_num += 1
        
        y += DECALAGE_Y
        ligne_num += 1
    
    nb_lignes_completees = ligne_num - 1
    derniere_position_y = (nb_lignes_completees - 1) * DECALAGE_Y
    espace_restant_y = img_hauteur - (derniere_position_y + HAUTEUR_FENETRE)
    
    nb_cols_completees = max([p[3] for p in positions]) if positions else 0
    derniere_position_x = (nb_cols_completees - 1) * DECALAGE_X if nb_cols_completees > 0 else 0
    espace_restant_x = img_largeur - (derniere_position_x + LARGEUR_FENETRE)
    
    print(f"\n📊 CALCUL ESPACE RESTANT :")
    print(f"  Lignes complètes  : {nb_lignes_completees}")
    print(f"  Espace restant Y  : {espace_restant_y} px")
    print(f"  Colonnes complètes: {nb_cols_completees}")
    print(f"  Espace restant X  : {espace_restant_x} px")
    
    positions_ajoutees = 0
    
    if espace_restant_y > 0 and espace_restant_y < HAUTEUR_FENETRE:
        y_dernier = img_hauteur - HAUTEUR_FENETRE
        if y_dernier >= 0:
            print(f"  ✅ Ajout ligne inférieure (y={y_dernier})")
            x = 0
            col_num = 1
            
            while x + LARGEUR_FENETRE <= img_largeur:
                existe = any(abs(p[0] - x) < 10 and abs(p[1] - y_dernier) < 10 for p in positions)
                if not existe:
                    positions.append((x, y_dernier, ligne_num, col_num))
                    positions_ajoutees += 1
                x += DECALAGE_X
                col_num += 1
            
            if espace_restant_x > 0:
                x_dernier = img_largeur - LARGEUR_FENETRE
                existe = any(abs(p[0] - x_dernier) < 10 and abs(p[1] - y_dernier) < 10 for p in positions)
                if not existe and x_dernier >= 0:
                    positions.append((x_dernier, y_dernier, ligne_num, col_num))
                    positions_ajoutees += 1
    
    if espace_restant_x > 0 and espace_restant_x < LARGEUR_FENETRE:
        x_dernier = img_largeur - LARGEUR_FENETRE
        if x_dernier >= 0:
            print(f"  ✅ Ajout colonne droite (x={x_dernier})")
            for ligne in range(1, nb_lignes_completees + 1):
                y_ligne = (ligne - 1) * DECALAGE_Y
                if y_ligne + HAUTEUR_FENETRE <= img_hauteur:
                    existe = any(abs(p[0] - x_dernier) < 10 and abs(p[1] - y_ligne) < 10 for p in positions)
                    if not existe:
                        positions.append((x_dernier, y_ligne, ligne, nb_cols_completees + 1))
                        positions_ajoutees += 1
    
    nb_lignes = max(pos[2] for pos in positions) if positions else 0
    nb_colonnes = max(pos[3] for pos in positions) if positions else 0
    
    print(f"\n✓ Matrice générée : {nb_colonnes} col × {nb_lignes} lignes")
    print(f"✓ Positions de base : {len(positions) - positions_ajoutees}")
    print(f"✓ Positions ajoutées (espace restant) : {positions_ajoutees}")
    print(f"✓ Total positions à tester : {len(positions)}")
    
    return positions

def auto_rotate_crop(crop):
    for angle in [0, 90, 180, 270]:
        M = cv2.getRotationMatrix2D((crop.shape[1]//2, crop.shape[0]//2), angle, 1.0)
        rot = cv2.warpAffine(crop, M, (crop.shape[1], crop.shape[0]))
        try:
            res = decode(rot, max_count=1, timeout=100)
            if res:
                return rot
        except:
            pass
    return crop

def decoder_fenetre(args):
    idx, x, y, ligne, col, fenetre = args
    
    if fenetre.size == 0:
        return (idx, x, y, ligne, col, None, False)
    
    fenetre = auto_rotate_crop(fenetre)
    
    for scale in FACTEURS_ZOOM:
        fenetre_large = cv2.resize(fenetre, None, fx=scale, fy=scale, 
                                   interpolation=cv2.INTER_CUBIC)
        
        try:
            resultats = decode(fenetre_large, timeout=TIMEOUT_DECODAGE, max_count=1)
            if resultats:
                data = resultats[0].data.decode('utf-8')
                match = re.search(r'([a-z]\d{7})', data, re.IGNORECASE)
                if match:
                    return (idx, x, y, ligne, col, match.group(1).lower(), True)
        except:
            pass
        
        gray = cv2.cvtColor(fenetre_large, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))
        enhanced = clahe.apply(gray)
        
        try:
            resultats = decode(enhanced, timeout=TIMEOUT_DECODAGE, max_count=1)
            if resultats:
                data = resultats[0].data.decode('utf-8')
                match = re.search(r'([a-z]?\d{7})', data, re.IGNORECASE)
                if match:
                    return (idx, x, y, ligne, col, match.group(1).lower(), True)
        except:
            pass
    return (idx, x, y, ligne, col, None, False)

# ==========================================================
# ✅ BARRE DE PROGRESSION
# ==========================================================

def afficher_barre_progression(total, titre="🔍 Scan en cours..."):
    """Affiche une fenêtre avec barre de progression"""
    
    root_progress = tk.Tk()
    root_progress.title(titre)
    root_progress.geometry("600x250")
    root_progress.configure(bg='#2C3E50')
    root_progress.resizable(False, False)
    
    # Titre
    tk.Label(root_progress, text=titre, 
             font=('Arial', 18, 'bold'), bg='#2C3E50', fg='white').pack(pady=20)
    
    # Label progression
    label_progress = tk.Label(root_progress, text="Démarrage...", 
                             font=('Arial', 13), bg='#2C3E50', fg='#ECF0F1')
    label_progress.pack(pady=10)
    
    # Barre de progression
    from tkinter import ttk
    progress_bar = ttk.Progressbar(root_progress, length=500, mode='determinate', maximum=total)
    progress_bar.pack(pady=15)
    
    # Temps estimé
    label_temps = tk.Label(root_progress, text="Temps estimé : Calcul...", 
                          font=('Arial', 11), bg='#2C3E50', fg='#95A5A6')
    label_temps.pack(pady=5)
    
    # Pourcentage
    label_pourcent = tk.Label(root_progress, text="0%", 
                             font=('Arial', 16, 'bold'), bg='#2C3E50', fg='#3498DB')
    label_pourcent.pack(pady=10)
    
    root_progress.update()
    
    return root_progress, progress_bar, label_progress, label_temps, label_pourcent

def filtrer_doublons(detections, tolerance=TOLERANCE_DOUBLON):
    qr_uniques = {}
    
    for x, y, ligne, col, numero in detections:
        if numero not in qr_uniques:
            qr_uniques[numero] = [(x, y, ligne, col)]
        else:
            positions = qr_uniques[numero]
            est_doublon = False
            
            for px, py, _, _ in positions:
                distance = np.sqrt((x - px)**2 + (y - py)**2)
                if distance < tolerance:
                    est_doublon = True
                    break
            
            if not est_doublon:
                positions.append((x, y, ligne, col))
    
    resultat = {}
    for numero, positions in qr_uniques.items():
        x_moyen = int(np.mean([p[0] for p in positions]))
        y_moyen = int(np.mean([p[1] for p in positions]))
        ligne_moy = int(np.mean([p[2] for p in positions]))
        col_moy = int(np.mean([p[3] for p in positions]))
        resultat[numero] = (x_moyen, y_moyen, ligne_moy, col_moy)
    
    return resultat

def visualiser_toutes_detections_couleurs_uniques(img, detections_brutes):
    img_vis = img.copy()
    
    numeros_uniques = sorted(list(set([det[4] for det in detections_brutes])))
    
    print(f"\n🎨 Génération visualisation :")
    print(f"  {len(numeros_uniques)} DataMatrix différents")
    print(f"  {len(detections_brutes)} détections totales")
    
    compteur = {}
    for det in detections_brutes:
        numero = det[4]
        compteur[numero] = compteur.get(numero, 0) + 1
    
    print(f"\n📊 Détections par DataMatrix :")
    
    numeros_avec_positions = []
    for numero in compteur.keys():
        premiere_detection = None
        for det in detections_brutes:
            if det[4] == numero:
                premiere_detection = (det[1], det[0])
                break
        if premiere_detection:
            numeros_avec_positions.append((numero, premiere_detection[0], premiere_detection[1]))
    
    numeros_avec_positions.sort(key=lambda item: (item[1], item[2]))
    
    for numero, y, x in numeros_avec_positions:
        print(f"  {numero} : {compteur[numero]} détections → {compteur[numero]} couleurs différentes")
    
    for i, (x, y, ligne, col, numero) in enumerate(detections_brutes):
        couleur = generer_couleur_detection(i)
        
        cv2.rectangle(img_vis, (x, y), 
                     (x + LARGEUR_FENETRE, y + HAUTEUR_FENETRE), 
                     couleur, 3)
        
        cv2.putText(img_vis, numero[-4:], (x+5, y+20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, couleur, 1)
        
        cv2.putText(img_vis, str(i+1), (x+5, y+40),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.3, couleur, 1)
    
    y_legend = 30
    for numero in numeros_uniques[:20]:
        indices = [i for i, det in enumerate(detections_brutes) if det[4] == numero]
        
        x_legend = 10
        for idx in indices[:5]:
            couleur = generer_couleur_detection(idx)
            cv2.rectangle(img_vis, (x_legend, y_legend), 
                         (x_legend+20, y_legend+20), couleur, -1)
            x_legend += 25
        
        cv2.putText(img_vis, f"{numero} ({compteur[numero]}x)", 
                   (x_legend+5, y_legend+15),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.35, (255, 255, 255), 1)
        y_legend += 25
    
    scale = 0.35
    cv2.imwrite('01_toutes_detections_couleurs_uniques.jpg', 
                cv2.resize(img_vis, None, fx=scale, fy=scale))
    
    print(f"\n✓ Sauvegardé : 01_toutes_detections_couleurs_uniques.jpg")
    print(f"  → {len(detections_brutes)} carrés, chacun couleur unique")

# ==========================================================
# 🚀 MAIN
# ==========================================================

def main():
    fichier_config = Path("config_premier_panneau.json")
    
    # ✅ INTERFACE GRAPHIQUE UNIQUE (Mode + Nombre + Fiducials)
    mode, choix_fiducials, nombre_utilisateur = interface_validation_complete()
    
    if not mode:
        print("❌ Aucun mode sélectionné")
        return None, None
    
    print("\n" + "="*60)
    print("🚀 BALAYAGE : ESPACE RESTANT + COULEURS UNIQUES")
    print("="*60)
    print(f"Mode sélectionné : {mode}")
    if nombre_utilisateur > 0:
        print(f"Nombre attendu : {nombre_utilisateur} DataMatrix")
    
    print(f"\n📷 Chargement : {IMAGE_PATH}")
    img = cv2.imread(IMAGE_PATH)
    if img is None:
        raise FileNotFoundError(f"❌ Impossible de charger {IMAGE_PATH}")
    
    h_img, w_img = img.shape[:2]
    print(f"✓ Image : {w_img} × {h_img} px")
    
    fiducials = []  # Par défaut vide
    
    if mode == "1":
        print("\n📋 MODE : PREMIER PANNEAU (apprentissage)")
        print("⏱️  Durée estimée : ~30 secondes")
        
        if choix_fiducials == "OUI":
            print("\n🎯 Ouverture de l'interface de définition des fiducials...")
            fiducials = interface_cliquer_fiducials(img, NOMBRE_FIDUCIALS)
            if fiducials is None:
                print("❌ Définition des fiducials annulée")
                fiducials = []
            else:
                print(f"✅ {len(fiducials)} fiducials définis")
        else:
            print("✓ Scan sans fiducials")
    
    elif mode == "2":
        if not fichier_config.exists():
            print("\n❌ ERREUR : Aucune configuration trouvée !")
            print("   Veuillez d'abord scanner le premier panneau (mode 1)")
            return None, None
        
        print("\n📋 MODE : PANNEAU SUIVANT (rapide)")
        print("⏱️  Durée estimée : ~5-10 secondes")
        
        with open(fichier_config, 'r') as f:
            config = json.load(f)
        
        fiducials = config.get('fiducials', [])
        positions_reference = config['positions_datamatrix']
        nombre_utilisateur = config.get('nombre_attendu', 0)
        
        print(f"✓ Configuration chargée du {config['date']}")
        print(f"✓ {len(positions_reference)} positions connues")
        if nombre_utilisateur > 0:
            print(f"✓ Nombre attendu : {nombre_utilisateur}")
    else:
        print("❌ Mode invalide")
        return None, None
    
    # Vérification fiducials si présents
    fiducials_manquants = []
    if fiducials:
        print("\n" + "="*60)
        print("🔍 VÉRIFICATION DES FIDUCIALS")
        print("="*60)
        
        fiducials_ok, fiducials_manquants = verifier_fiducials_visuels(img, fiducials)
        
        if not fiducials_ok:
            print("\n⚠️  ATTENTION : Certains fiducials ont des coordonnées invalides")
        else:
            print("\n✅ Tous les fiducials sont valides !")
    
    if mode == "1":
        positions = generer_matrice_balayage(w_img, h_img)
    else:
        # ✅ MODE 2 : Scanner UNIQUEMENT les positions connues
        positions = []
        for idx, pos in enumerate(positions_reference, 1):
            positions.append((
                pos['x'],
                pos['y'],
                pos.get('ligne', idx),  # Utiliser index si pas de ligne
                pos.get('colonne', idx)
            ))
        
        print(f"\n✅ Mode 2 : Scan ciblé sur {len(positions)} positions exactes du Mode 1")
        print(f"   (pas de balayage complet de la grille)")
    
    temps_estime = (len(positions) * TIMEOUT_DECODAGE / 1000) / MAX_WORKERS
    print(f"\n⏱️  Temps estimé : {temps_estime:.1f}s")
    
    print("\n" + "="*60)
    print("🔍 BALAYAGE EN COURS...")
    print("="*60)
    
    debut = time.time()
    
    args_list = []
    for idx, (x, y, ligne, col) in enumerate(positions):
        x2 = min(x + LARGEUR_FENETRE, w_img)
        y2 = min(y + HAUTEUR_FENETRE, h_img)
        fenetre = img[y:y2, x:x2]
        args_list.append((idx, x, y, ligne, col, fenetre))
    
    detections_brutes = []
    
    
    # ✅ AFFICHER LA BARRE DE PROGRESSION
    root_prog, pbar, label_prog, label_temps, label_pourcent = afficher_barre_progression(
        len(args_list), 
        f"🔍 MODE {mode} - Scan en cours..."
)

    temps_debut_scan = time.time()

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        resultats = []
        futures = [executor.submit(decoder_fenetre, arg) for arg in args_list]
    
        for i, future in enumerate(futures, 1):
            result = future.result()
            resultats.append(result)
        
            # Mise à jour de la barre
            pbar['value'] = i
            pourcentage = int((i / len(args_list)) * 100)
            label_pourcent.config(text=f"{pourcentage}%")
            label_prog.config(text=f"Position {i}/{len(args_list)}")
        
            # Calcul temps restant
            temps_ecoule = time.time() - temps_debut_scan
            if i > 0:
                temps_moyen = temps_ecoule / i
                temps_restant = temps_moyen * (len(args_list) - i)
                label_temps.config(text=f"Temps restant : ~{int(temps_restant)}s")
        
            root_prog.update()

    root_prog.destroy()

    nb_tests = len(resultats)
    nb_detections = sum(1 for _, _, _, _, _, _, success in resultats if success)

    print(f"\n✓ Balayage terminé")
    print(f"  {nb_tests} fenêtres testées")
    print(f"  {nb_detections} DataMatrix détectés (avec doublons)")
    
    for idx, x, y, ligne, col, numero, success in resultats:
        if success and numero:
            detections_brutes.append((x, y, ligne, col, numero))
    
    temps_balayage = time.time() - debut
    
    print("\n" + "="*60)
    print("🔄 FILTRAGE DES DOUBLONS")
    print("="*60)
    
    detections_uniques = filtrer_doublons(detections_brutes, TOLERANCE_DOUBLON)
    
    print(f"✓ {len(detections_brutes)} brutes → {len(detections_uniques)} uniques")
    
    dm_tries = sorted(detections_uniques.items(), 
                     key=lambda item: (item[1][1], item[1][0]))
    
    print("\n" + "="*60)
    print("🔢 ANALYSE DE LA GRILLE")
    print("="*60)
    
    nombre_attendu = calculer_nombre_attendu_datamatrix(detections_uniques, nombre_utilisateur)
    
    print("\n" + "="*60)
    print("📊 RÉSULTATS FINAUX")
    print("="*60)
    print(f"⏱️  Temps         : {temps_balayage:.2f}s")
    print(f"📐 Positions     : {len(positions)}")
    print(f"✅ DataMatrix    : {len(detections_uniques)}")
    print("="*60)
    
    numeros_manquants = []
    positions_manquantes = []
    
    if len(detections_uniques) < nombre_attendu:
        nb_manquants = nombre_attendu - len(detections_uniques)
        
        print("\n" + "="*60)
        print("⚠️  ALERTE : DATAMATRIX MANQUANTS")
        print("="*60)
        print(f"\n❌ {len(detections_uniques)}/{nombre_attendu} DataMatrix détectés")
        
        numeros_manquants = detecter_numeros_manquants(detections_uniques)
        positions_manquantes = detecter_positions_manquantes_grille(detections_uniques)
        
        print(f"\n⚠️  {nb_manquants} DataMatrix non détecté(s)")
        print("="*60)
    elif len(detections_uniques) > nombre_attendu:
        print(f"\n⚠️  ATTENTION : {len(detections_uniques)} DataMatrix détectés")
        print(f"   (attendu : {nombre_attendu})")
    else:
        print(f"\n✅ SUCCÈS : {len(detections_uniques)}/{nombre_attendu} DataMatrix détectés !")
    
    if detections_uniques:
        print("\n✅ NUMÉROS DÉTECTÉS (ordre position physique) :")
        print("-"*60)
        for i, (numero, (x, y, ligne, col)) in enumerate(dm_tries, 1):
            cx = x + TAILLE_ETIQUETTE + 5
            cy = y + TAILLE_ETIQUETTE + 5
            print(f"{i:2d}.  {numero}  ({cx:4d}, {cy:4d})  L{ligne:2d}C{col:2d}")
        print("-"*60)
    
    print("\n" + "="*60)
    print("🖥️  OUVERTURE INTERFACE DE VALIDATION...")
    print("="*60)
    
    action, datamatrix_ajoutes = afficher_interface_validation(
        img, detections_uniques, fiducials, nombre_attendu,
        numeros_manquants, fiducials_manquants, positions_manquantes,
        mode_scan=mode
    )
    
    # ✅ TRAITER LES DATAMATRIX AJOUTÉS MANUELLEMENT
    if mode == "1":
        # ✅ detections_uniques contient DÉJÀ les manuels (ajoutés ligne ~1360)
        toutes_positions = []
        
        # Construire la liste depuis detections_uniques (qui a les 20)
        for numero, (x, y, ligne, col) in detections_uniques.items():
            toutes_positions.append({
                "numero": numero,
                "ligne": ligne,
                "colonne": col,
                "x": x,
                "y": y,
                "type": "auto"
            })
        
        # NE PLUS AJOUTER datamatrix_ajoutes (déjà dans detections_uniques)
        
        # ✅ AFFICHER LE RÉSUMÉ
        nb_auto = len(detections_uniques) - len(datamatrix_ajoutes)
        nb_manuels = len(datamatrix_ajoutes)
        
        print(f"\n💾 SAUVEGARDE MODE 1 :")
        print(f"   Total positions : {len(toutes_positions)}")
        print(f"   - Automatiques  : {nb_auto}")
        print(f"   - Manuelles     : {nb_manuels}")
        print(f"   - Attendu       : {nombre_attendu}")

        # ✅ RECALCULER LE TOTAL APRÈS AJOUT
        print(f"\n📊 TOTAL FINAL : {len(detections_uniques)} DataMatrix (détectés + manuels)")
    
    if action == "REFAIRE":
        print("\n🔄 Nouveau scan demandé...")
        return main()
    
    elif action == "AJUSTER":
        print("\n🔧 Mode ajustement des zones...")
        nouveaux_fiducials = interface_cliquer_fiducials(img, NOMBRE_FIDUCIALS)
        if nouveaux_fiducials:
            print("✅ Fiducials ajustés, relance du scan...")
            if mode == "1":
                fiducials = nouveaux_fiducials
                return main()
        else:
            print("❌ Ajustement annulé")
            return None, None
    
    elif action == "VALIDER":
        print("\n✅ Validation confirmée, on continue...")
    else:
        print("\n❌ Validation annulée")
        return None, None

    # ========== ✅ INTERFACE DÉPANNALISATION
    # ✅ DEMANDER D'ABORD SI L'UTILISATEUR VEUT DÉPANNALISER
    root_depan_choix = tk.Tk()
    root_depan_choix.title("🔧 DÉPANNALISATION")
    root_depan_choix.geometry("600x300")
    root_depan_choix.configure(bg='#ECF0F1')

    veut_depannaliser = tk.BooleanVar(value=False)

    tk.Label(root_depan_choix, text="🔧 DÉPANNALISATION", 
            font=('Arial', 20, 'bold'), bg='#ECF0F1', fg='#2C3E50').pack(pady=20)

    tk.Label(root_depan_choix, text="Voulez-vous dépannaliser maintenant ?", 
            font=('Arial', 14), bg='#ECF0F1', fg='#34495E').pack(pady=20)

    frame_btns_depan = tk.Frame(root_depan_choix, bg='#ECF0F1')
    frame_btns_depan.pack(pady=30)

    def choisir_oui_depan():
        veut_depannaliser.set(True)
        root_depan_choix.quit()

    def choisir_non_depan():
        veut_depannaliser.set(False)
        root_depan_choix.quit()

    tk.Button(frame_btns_depan, text="✅ OUI", command=choisir_oui_depan,
             bg='#27AE60', fg='white', font=('Arial', 14, 'bold'),
             width=15, height=3, cursor='hand2', relief=tk.RAISED, bd=4).pack(side=tk.LEFT, padx=20)

    tk.Button(frame_btns_depan, text="❌ NON", command=choisir_non_depan,
             bg='#E74C3C', fg='white', font=('Arial', 14, 'bold'),
             width=15, height=3, cursor='hand2', relief=tk.RAISED, bd=4).pack(side=tk.LEFT, padx=20)

    root_depan_choix.mainloop()
    try:
        root_depan_choix.destroy()
    except:
        pass

    # ✅ SI OUI, CONTINUER AVEC L'INTERFACE DE SAISIE
    if veut_depannaliser.get():
        print("\n🔧 Dépannalisation sélectionnée...")
    
        # ========== ✅ DÉPANNALISATION ==========
        def run_py_json(script_path, args_list):
            sp = Path(script_path)
            if not sp.exists():
                return {"success": False, "message": f"Script introuvable: {script_path}"}
            cmd = [sys.executable, str(sp)] + args_list
            print("\n▶️ Exécution :", " ".join(cmd))
            res = subprocess.run(cmd, text=True, capture_output=True, cwd=str(sp.parent))
            if res.stdout:
                try:
                    return json.loads(res.stdout)
                except:
                    return {"success": (res.returncode == 0), "message": "Réponse non-JSON", "data": res.stdout}
            return {"success": False, "message": res.stderr or "Aucune sortie"}
    
        def extract_session_id(payload):
            if not isinstance(payload, dict):
                return None
            sid = (payload.get("sessionId") or (payload.get("data") or {}).get("sessionId"))
            if sid:
                return sid
            d = payload.get("data")
            if isinstance(d, dict):
                d2 = d.get("data")
                if isinstance(d2, dict):
                    return d2.get("sessionId")
            return None
    
        infos_depan = interface_depannalisation()
    
        if infos_depan:
            GEP_OPEN = r"Z:\IT\Python\gep_api\gep_api_open_session.py"
            GEP_CLOSE = r"Z:\IT\Python\gep_api\gep_api_close_session.py"
        
            open_result = run_py_json(GEP_OPEN, [infos_depan['user_code'], infos_depan['production_id']])
            print("\n=== Résultat ouverture ===")
            print(json.dumps(open_result, indent=2, ensure_ascii=False))
        
            open_success = bool(open_result.get("success"))
            session_id = extract_session_id(open_result)
        
            if open_success:
                print(f"\n✅ Session ouverte avec succès. sessionId = {session_id}")
            else:
                print("\n❌ Échec de l'ouverture de session.")
        
            if session_id and Path(GEP_CLOSE).exists():
                fermer = infos_depan['demander_fermeture']()
            
                if fermer:
                    close_result = run_py_json(GEP_CLOSE, [str(session_id)])
                    print("\n=== Résultat fermeture ===")
                    print(json.dumps(close_result, indent=2, ensure_ascii=False))
                    if close_result.get("success"):
                        print("✅ Session fermée.")
                    else:
                        print("❌ Échec de la fermeture de session.")
                else:
                    print("ℹ️ Session laissée ouverte.")
        else:
            print("\n❌ Dépannalisation annulée par l'utilisateur")
    else:
        print("\n✅ Dépannalisation ignorée, on continue...")
    # ========== FIN DÉPANNALISATION ==========
    if mode == "1":
        # ✅ CONSTRUIRE LA LISTE COMPLÈTE : détectés + manuels
        toutes_positions = []
        
        # 1. Ajouter les détections automatiques
        for numero, (x, y, ligne, col) in detections_uniques.items():
            toutes_positions.append({
                "numero": numero,
                "ligne": ligne,
                "colonne": col,
                "x": x,
                "y": y,
                "type": "auto"
            })
        
        # 2. ✅ AJOUTER LES AJOUTS MANUELS (CRITIQUE)
        for idx, dm in enumerate(datamatrix_ajoutes, 1):
            toutes_positions.append({
                "numero": dm.get('numero', '???'),
                "ligne": 0,  # Pas de grille pour les manuels
                "colonne": 0,
                "x": dm['x'],
                "y": dm['y'],
                "type": "manuel"
            })
        
        # ✅ AFFICHER LE RÉSUMÉ
        print(f"\n💾 SAUVEGARDE MODE 1 :")
        print(f"   Total positions : {len(toutes_positions)}")
        print(f"   - Automatiques  : {len(detections_uniques)}")
        print(f"   - Manuelles     : {len(datamatrix_ajoutes)}")
        print(f"   - Attendu       : {nombre_attendu}")
        
        # ✅ VÉRIFICATION AVANT SAUVEGARDE
        if len(toutes_positions) != nombre_attendu:
            print(f"\n⚠️  ATTENTION : {len(toutes_positions)} positions vs {nombre_attendu} attendus")
        
        config = {
            "date": time.strftime('%Y-%m-%d %H:%M:%S'),
            "fiducials": fiducials,
            "nombre_attendu": nombre_attendu,
            "positions_datamatrix": toutes_positions,  # ✅ LISTE COMPLÈTE
            "grille": {
                "lignes": max(pos[2] for pos in positions) if positions else 0,
                "colonnes": max(pos[3] for pos in positions) if positions else 0
            }
        }
        
        with open(fichier_config, 'w') as f:
            json.dump(config, f, indent=2)
        
        print(f"\n✅ Configuration sauvegardée dans {fichier_config}")
        print(f"   {len(toutes_positions)} positions enregistrées")
        
        # ✅ VÉRIFICATION FINALE
        if len(toutes_positions) == nombre_attendu:
            print(f"   ✅ Correspondance parfaite : {nombre_attendu}/{nombre_attendu}")
        else:
            print(f"   ⚠️  Écart : {len(toutes_positions)} sauvegardées vs {nombre_attendu} attendus")
    
    print("\n" + "="*60)
    print("🎨 CRÉATION VISUALISATIONS")
    print("="*60)
    
    visualiser_toutes_detections_couleurs_uniques(img, detections_brutes)
    
    print("✓ Fichiers sauvegardés :")
    print("  - 01_toutes_detections_couleurs_uniques.jpg")
    if mode == "1":
        print("  - config_premier_panneau.json")
    
    print("\n" + "="*60)
    print("✅ TRAITEMENT TERMINÉ")
    print("="*60)
    print(f"\n📊 {len(detections_uniques)} DataMatrix en {temps_balayage:.2f}s")
    if datamatrix_ajoutes:
        print(f"➕ {len(datamatrix_ajoutes)} DataMatrix ajouté(s) manuellement")
    print(f"📐 {len(positions)} positions testées")
    print(f"🎨 {len(detections_brutes)} détections totales")
    
    return detections_uniques, detections_brutes

if __name__ == "__main__":
    try:
        detections_uniques, detections_brutes = main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Interruption")
    except Exception as e:
        print(f"\n❌ Erreur : {e}")
        import traceback
        traceback.print_exc()
